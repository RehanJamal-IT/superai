"""
RJ Vision - SuperAI's own screen-understanding module (no UI-TARS, nothing external to depend on).

How it finds things on screen (fast -> smart):
  1. OCR  (RapidOCR, runs locally, ONNX)         -> finds any visible text and its exact position
  2. Windows UI Automation (pywinauto)          -> real buttons / menus / fields with exact rectangles
  3. Set-of-Marks + local vision model (Qwen3-VL)-> numbers every candidate, the VLM picks the right one
  4. Direct VLM pointing + zoom refinement       -> for icons / games / anything without text
All models are stored on your D: drive, so it keeps working even if a website or company disappears.
"""
import base64
import ctypes
import difflib
import io
import json
import os
import re
import sys
import time

from PIL import Image, ImageDraw, ImageFont

from core.config import SCREENSHOTS_DIR

# physical pixel coordinates on high-DPI laptops (important for correct clicks)
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

_ocr_engine = None
VLM_MAX_SIDE = 1400


# ---------------------------------------------------------------- capture
def capture(monitor=1):
    """Return (PIL image, (left, top)) of a monitor. monitor=0 = all screens."""
    import mss
    with mss.mss() as sct:
        mons = sct.monitors
        mon = mons[monitor] if monitor < len(mons) else mons[1]
        shot = sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        return img, (mon["left"], mon["top"])


def save(img, prefix="screen"):
    path = os.path.join(SCREENSHOTS_DIR, f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}.png")
    img.save(path)
    return path


def to_b64(img, max_side=VLM_MAX_SIDE):
    """Resize for the vision model; returns (b64, scale) where original = model * scale."""
    w, h = img.size
    scale = max(w, h) / max_side if max(w, h) > max_side else 1.0
    if scale != 1.0:
        img = img.resize((int(w / scale), int(h / scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode(), scale, img.size


# ---------------------------------------------------------------- OCR
def ocr(img):
    """List of {'text', 'box':(x1,y1,x2,y2), 'score'} in image pixels."""
    global _ocr_engine
    if _ocr_engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError:                      # newer package name (Python 3.13+)
            from rapidocr import RapidOCR
        _ocr_engine = RapidOCR()
    import numpy as np
    out = _ocr_engine(np.array(img))
    if isinstance(out, tuple):                   # rapidocr_onnxruntime: (result, elapse)
        result = out[0] or []
    else:                                        # rapidocr 3.x: object with boxes/txts/scores
        boxes = getattr(out, "boxes", None)
        result = list(zip(boxes, out.txts, out.scores)) if boxes is not None else []
    items = []
    for box, text, score in result:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append({"text": text, "box": (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))),
                      "score": float(score), "src": "ocr"})
    return items


# ---------------------------------------------------------------- Windows UI Automation
def active_window_title():
    try:
        import pygetwindow as gw
        w = gw.getActiveWindow()
        return w.title if w else ""
    except Exception:
        return ""


def uia_elements(limit=250):
    """Clickable elements of the foreground window with screen rectangles."""
    if sys.platform != "win32":
        return []
    try:
        from pywinauto import Desktop
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        win = Desktop(backend="uia").window(handle=hwnd)
        wanted = {"Button", "MenuItem", "Hyperlink", "Edit", "ListItem", "TabItem", "CheckBox",
                  "RadioButton", "ComboBox", "TreeItem", "Text", "DataItem", "SplitButton", "Image"}
        out = []
        for el in win.descendants():
            try:
                info = el.element_info
                ctype = info.control_type
                name = (info.name or "").strip()
                if ctype not in wanted or not el.is_visible():
                    continue
                r = info.rectangle
                if r.width() < 4 or r.height() < 4:
                    continue
                if ctype == "Text" and not name:
                    continue
                out.append({"text": name or f"<{ctype}>", "type": ctype,
                            "box": (r.left, r.top, r.right, r.bottom), "src": "uia"})
                if len(out) >= limit:
                    break
            except Exception:
                continue
        return out
    except Exception:
        return []


# ---------------------------------------------------------------- vision model
def ask_vlm(img, prompt):
    from core.llm import local_eyes, cloud_brain, LLMError
    from core.config import config
    b64, scale, size = to_b64(img)
    msgs = [{"role": "user", "content": prompt, "images": [b64]}]
    try:
        return local_eyes().chat(msgs, temperature=0.1)["content"], scale, size
    except LLMError:
        if config["mode"] != "local" and cloud_brain():
            return cloud_brain().chat(msgs)["content"], scale, size
        raise


def describe(question="Describe everything visible on this screen in detail."):
    img, _ = capture()
    text, _, _ = ask_vlm(img, question)
    return text


# ---------------------------------------------------------------- set-of-marks
def draw_marks(img, items):
    im = img.copy()
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("arialbd.ttf", 16)
    except Exception:
        font = ImageFont.load_default()
    colors = ["#ff0040", "#00a2ff", "#00c853", "#ff9100", "#d500f9"]
    for i, it in enumerate(items):
        x1, y1, x2, y2 = it["box"]
        c = colors[i % len(colors)]
        d.rectangle([x1, y1, x2, y2], outline=c, width=2)
        label = str(i)
        tw = d.textlength(label, font=font) if hasattr(d, "textlength") else 10 * len(label)
        d.rectangle([x1, max(0, y1 - 18), x1 + tw + 6, max(18, y1)], fill=c)
        d.text((x1 + 3, max(0, y1 - 18)), label, fill="white", font=font)
    return im


def _similar(a, b):
    a, b = a.lower().strip(), b.lower().strip()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if b in a and len(b) >= 3:
        return 0.9 if len(a) < len(b) * 2.5 else 0.75
    return difflib.SequenceMatcher(None, a, b).ratio()


def _center(box, offset):
    x1, y1, x2, y2 = box
    return (x1 + x2) // 2 + offset[0], (y1 + y2) // 2 + offset[1]


def _dedupe(items):
    out = []
    for it in items:
        cx, cy = (it["box"][0] + it["box"][2]) / 2, (it["box"][1] + it["box"][3]) / 2
        if any(abs(cx - (o["box"][0] + o["box"][2]) / 2) < 8 and abs(cy - (o["box"][1] + o["box"][3]) / 2) < 8
               for o in out):
            continue
        out.append(it)
    return out


def locate(target, use_vlm=True):
    """
    Find `target` (e.g. "Save button", "the search box", "Chrome icon on taskbar") on the primary screen.
    Returns dict: {x, y (absolute screen), method, label, confidence} or {error}.
    """
    img, offset = capture()
    ocr_items = []
    try:
        ocr_items = ocr(img)
    except Exception as e:
        print("OCR error:", e)
    # UIA returns absolute screen coords -> convert into image coords
    ui_items = []
    for it in uia_elements():
        x1, y1, x2, y2 = it["box"]
        it["box"] = (x1 - offset[0], y1 - offset[1], x2 - offset[0], y2 - offset[1])
        if x2 - offset[0] > 0 and y2 - offset[1] > 0 and x1 - offset[0] < img.width and y1 - offset[1] < img.height:
            ui_items.append(it)

    # strip words like "button"/"click" to get the label text
    label = re.sub(r"\b(the|button|icon|link|menu|tab|field|box|click|on|option|item)\b", "", target, flags=re.I)
    label = re.sub(r"[\"'`]", "", label).strip() or target

    # 1+2: exact-ish text match
    scored = sorted(((max(_similar(it["text"], label), _similar(it["text"], target)), it)
                     for it in ui_items + ocr_items), key=lambda t: -t[0])
    if scored and scored[0][0] >= 0.92:
        best = [s for s in scored if s[0] >= scored[0][0] - 0.01]
        if len(best) == 1 or not use_vlm:
            x, y = _center(best[0][1]["box"], offset)
            return {"x": x, "y": y, "method": best[0][1]["src"], "label": best[0][1]["text"], "confidence": best[0][0]}

    if not use_vlm:
        return {"error": f"'{target}' not found as text on screen."}

    # 3: set-of-marks
    cands = _dedupe(ui_items + ocr_items)
    if scored:
        top = [it for s, it in scored[:40] if s > 0.3]
        rest = [c for c in cands if c not in top]
        cands = top + rest
    cands = cands[:160]
    if cands:
        marked = draw_marks(img, cands)
        listing = "\n".join(f"{i}: {c['text'][:40]} ({c.get('type', c['src'])})" for i, c in enumerate(cands))
        prompt = (f"The screenshot has numbered boxes. Which box number is: \"{target}\"?\n"
                  f"Box list (number: text):\n{listing}\n\n"
                  "Answer ONLY with JSON like {\"box\": 12}. If none matches, answer {\"box\": -1}.")
        try:
            ans, _, _ = ask_vlm(marked, prompt)
            m = re.search(r"-?\d+", ans or "")
            if m:
                n = int(m.group())
                if 0 <= n < len(cands):
                    x, y = _center(cands[n]["box"], offset)
                    save(marked, "marks")
                    return {"x": x, "y": y, "method": "vision-marks", "label": cands[n]["text"], "confidence": 0.8}
        except Exception as e:
            print("VLM marks error:", e)

    # 4: direct pointing + zoom refinement
    try:
        prompt = (f"Find \"{target}\" in this image. Reply ONLY JSON {{\"x\": <0-1000>, \"y\": <0-1000>}} = the "
                  "center of it in coordinates normalized to 0-1000 (0,0 = top-left, 1000,1000 = bottom-right), "
                  "or {\"x\": -1, \"y\": -1} if not visible.")
        ans, scale, size = ask_vlm(img, prompt)
        pt = _parse_point(ans, size)
        if pt:
            px, py = int(pt[0] * scale), int(pt[1] * scale)
            # zoom 2x around the point and ask again for precision
            r = 220
            box = (max(0, px - r), max(0, py - r), min(img.width, px + r), min(img.height, py + r))
            crop = img.crop(box).resize(((box[2] - box[0]) * 2, (box[3] - box[1]) * 2), Image.LANCZOS)
            ans2, s2, size2 = ask_vlm(crop, prompt)
            pt2 = _parse_point(ans2, size2)
            if pt2:
                px = box[0] + int(pt2[0] * s2 / 2)
                py = box[1] + int(pt2[1] * s2 / 2)
            return {"x": px + offset[0], "y": py + offset[1], "method": "vision-point", "label": target,
                    "confidence": 0.6}
    except Exception as e:
        return {"error": f"Vision model error: {e}"}
    return {"error": f"Could not find '{target}' on screen."}


def _parse_point(ans, size):
    if not ans:
        return None
    try:
        obj = json.loads(re.search(r"\{.*?\}", ans, re.S).group())
        x, y = float(obj.get("x", -1)), float(obj.get("y", -1))
    except Exception:
        nums = re.findall(r"-?\d+(?:\.\d+)?", ans)
        if len(nums) < 2:
            return None
        x, y = float(nums[0]), float(nums[1])
    if x < 0 or y < 0:
        return None
    if x <= 1.0 and y <= 1.0:                      # 0-1 fractions
        return x * size[0], y * size[1]
    if x <= 1000 and y <= 1000:                    # 0-1000 normalized (what we ask for; Qwen3-VL native)
        return x / 1000 * size[0], y / 1000 * size[1]
    return x, y                                    # model answered absolute pixels anyway


def screen_summary(max_items=120):
    """Cheap text 'view' of the screen that any (non-vision) brain can read."""
    img, offset = capture()
    lines = [f"Screen {img.width}x{img.height}, active window: '{active_window_title()}'"]
    ui = uia_elements(limit=max_items)
    if ui:
        lines.append("UI elements (type 'text' @ center x,y):")
        for it in ui[:max_items]:
            x, y = (it["box"][0] + it["box"][2]) // 2, (it["box"][1] + it["box"][3]) // 2
            lines.append(f"  {it['type']} '{it['text'][:60]}' @ {x},{y}")
    try:
        items = ocr(img)
        lines.append("Visible text (OCR) @ center x,y:")
        for it in items[:max_items * 2]:
            x, y = _center(it["box"], offset)
            lines.append(f"  '{it['text'][:80]}' @ {x},{y}")
    except Exception as e:
        lines.append(f"(OCR unavailable: {e})")
    path = save(img)
    lines.append(f"Screenshot saved: {path}")
    return "\n".join(lines)
