"""
VIDEO STUDIO - cartoon look + creator picture.

  style  "clean"   dark slides                      |  "cartoon"  bright, comic-style slides
  avatar "none"                                     |  "cartoon"  an ORIGINAL talking mascot (mouth moves with the voice)
         "photo"    YOUR picture in a ring that bounces/glows with the voice (optionally turned into a cartoon)

Everything is drawn locally with Pillow (+ OpenCV for the photo-to-cartoon filter). No internet, no extra cost.
HONEST NOTE: the mouth movement follows the loudness of the voice - it is not true lip-sync. A real talking-head of your
face needs heavy tools (Wav2Lip / SadTalker, GPU). Use only YOUR OWN photo (or someone who agreed).
"""
import math
import os
import random
import subprocess
import sys

W, H = 1920, 1080
AV = 440                     # avatar box size on the 1080p frame
FPS = 15
_NOWIN = {"creationflags": 0x08000000} if sys.platform == "win32" else {}

DEFAULT_LOOK = {"style": "clean", "avatar": "none", "photo": "", "photo_cartoon": True}


def get_look(d):
    look = dict(DEFAULT_LOOK)
    look.update((d or {}).get("look") or {})
    return look


def avatar_on(look):
    if look.get("avatar") == "cartoon":
        return True
    return look.get("avatar") == "photo" and bool(look.get("photo")) and os.path.exists(look["photo"])


# ------------------------------------------------------------------ cartoon slide
def _font(size):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\comicbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _wrap(draw, text, font, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def cartoon_slide(text, number, total, out, avatar=False, channel=""):
    from PIL import Image, ImageDraw
    rnd = random.Random(number * 7919)
    img = Image.new("RGB", (W, H), (135, 206, 250))
    dr = ImageDraw.Draw(img)
    for y in range(H):                                   # sky gradient
        t = y / H
        dr.line([(0, y), (W, y)], fill=(int(120 + 90 * t), int(200 + 40 * t), 255))
    for _ in range(5):                                   # clouds
        cx, cy = rnd.randint(100, W - 100), rnd.randint(60, 380)
        for dx, dy, r in ((0, 0, 60), (55, 15, 48), (-55, 15, 48), (20, -25, 44)):
            dr.ellipse([cx + dx - r, cy + dy - r, cx + dx + r, cy + dy + r], fill=(255, 255, 255))
    dr.rectangle([0, H - 150, W, H], fill=(110, 200, 110))   # ground
    dr.rectangle([0, H - 150, W, H - 135], fill=(80, 170, 90))
    for _ in range(6):                                   # stars
        sx, sy = rnd.randint(60, W - 60), rnd.randint(60, H - 220)
        r = rnd.randint(14, 26)
        pts = []
        for k in range(10):
            a = math.pi / 5 * k - math.pi / 2
            rr = r if k % 2 == 0 else r * 0.45
            pts.append((sx + rr * math.cos(a), sy + rr * math.sin(a)))
        dr.polygon(pts, fill=(255, 224, 70), outline=(60, 40, 20))
    area_w = (W - 900) if avatar else (W - 300)
    x0 = 100
    size = 130
    while size > 60:
        f = _font(size)
        lines = _wrap(dr, text or " ", f, area_w - 80)
        if len(lines) * size * 1.2 <= H - 480:
            break
        size -= 8
    f = _font(size)
    lh = int(size * 1.2)
    bh = len(lines) * lh + 80
    by = (H - 150 - bh) // 2
    dr.rounded_rectangle([x0, by, x0 + area_w, by + bh], radius=50, fill=(255, 255, 255), outline=(40, 40, 70), width=10)
    y = by + 40
    for ln in lines:
        tw = dr.textlength(ln, font=f)
        dr.text((x0 + (area_w - tw) / 2, y), ln, font=f, fill=(40, 40, 90))
        y += lh
    small = _font(34)
    dr.text((60, H - 70), channel or "", font=small, fill=(30, 80, 40))
    tag = f"{number}/{total}"
    dr.text((W - 60 - dr.textlength(tag, font=small), H - 70), tag, font=small, fill=(30, 80, 40))
    img.save(out)


# ------------------------------------------------------------------ avatars
def draw_mascot(level=0, blink=False, size=AV, smile=False):
    """Original friendly robot-like mascot. level 0..5 = how open the mouth is."""
    from PIL import Image, ImageDraw
    S = 2
    w, h = 440 * S, 500 * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ink = (35, 35, 60, 255)

    def rr(box, fill, r=40, wd=8):
        d.rounded_rectangle([v * S for v in box], radius=r * S, fill=fill, outline=ink, width=wd * S)

    def el(box, fill, wd=6):
        d.ellipse([v * S for v in box], fill=fill, outline=ink, width=wd * S)

    d.line([220 * S, 80 * S, 220 * S, 35 * S], fill=ink, width=10 * S)            # antenna
    el((198, 5, 242, 49), (255, 90, 90, 255))
    rr((100, 330, 340, 495), (255, 170, 60, 255), 50)                              # body
    el((70, 360, 120, 410), (255, 170, 60, 255))                                   # hands
    el((320, 360, 370, 410), (255, 170, 60, 255))
    el((20, 190, 70, 270), (130, 200, 255, 255))                                   # ears
    el((370, 190, 420, 270), (130, 200, 255, 255))
    rr((40, 80, 400, 380), (110, 190, 255, 255), 110)                              # head
    for ex in (150, 290):
        if blink:
            d.line([(ex - 35) * S, 205 * S, (ex + 35) * S, 205 * S], fill=ink, width=9 * S)
        else:
            el((ex - 42, 160, ex + 42, 250), (255, 255, 255, 255))
            el((ex - 16, 190, ex + 16, 226), ink, 1)
            d.ellipse([(ex - 8) * S, 196 * S, (ex + 2) * S, 206 * S], fill=(255, 255, 255, 255))
    d.ellipse([75 * S, 255 * S, 125 * S, 290 * S], fill=(255, 150, 170, 200))      # cheeks
    d.ellipse([315 * S, 255 * S, 365 * S, 290 * S], fill=(255, 150, 170, 200))
    cx, cy = 220, 312
    if level <= 0:
        d.arc([(cx - 55) * S, (cy - 30) * S, (cx + 55) * S, (cy + 25) * S], 20, 160, fill=ink, width=8 * S)
    else:
        mh = 10 + level * 12
        d.ellipse([(cx - 52) * S, (cy - 8) * S, (cx + 52) * S, (cy - 8 + mh) * S], fill=(120, 30, 50, 255),
                  outline=ink, width=6 * S)
        if level >= 3:
            d.ellipse([(cx - 28) * S, (cy - 8 + mh - 18) * S, (cx + 28) * S, (cy - 8 + mh - 2) * S], fill=(255, 120, 130, 255))
    im = im.resize((int(w / S * size / 440), int(h / S * size / 440)), Image.LANCZOS)
    return im


def cartoonize(src, out):
    """Turn a photo into a cartoon-style picture (OpenCV if present, else a Pillow fallback). Returns out."""
    try:
        import cv2
        import numpy as np
        img = cv2.imdecode(np.fromfile(src, dtype=np.uint8), cv2.IMREAD_COLOR)
        h, w = img.shape[:2]
        s = 720 / max(h, w)
        if s < 1:
            img = cv2.resize(img, (int(w * s), int(h * s)))
        col = img
        for _ in range(3):
            col = cv2.bilateralFilter(col, 9, 60, 60)
        col = (col // 28) * 28 + 14
        gray = cv2.medianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 7)
        edges = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 9, 7)
        edges = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
        res = cv2.bitwise_and(col.astype("uint8"), edges)
        ok, buf = cv2.imencode(".png", res)
        buf.tofile(out)
        return out
    except Exception:
        from PIL import Image, ImageFilter, ImageOps
        im = Image.open(src).convert("RGB")
        im.thumbnail((720, 720))
        pos = ImageOps.posterize(im.filter(ImageFilter.SMOOTH_MORE), 3)
        edge = ImageOps.invert(im.convert("L").filter(ImageFilter.FIND_EDGES)).point(lambda v: 255 if v > 215 else 0)
        pos.paste((30, 30, 50), mask=ImageOps.invert(edge))
        pos.save(out)
        return out


def _photo_base(look, project_folder):
    """Square RGBA of the creator picture (cartoonised if asked). Cached in the project folder."""
    from PIL import Image
    src = look["photo"]
    use = src
    if look.get("photo_cartoon", True):
        use = os.path.join(project_folder, "creator_cartoon.png")
        if not os.path.exists(use) or os.path.getmtime(use) < os.path.getmtime(src):
            cartoonize(src, use)
    im = Image.open(use).convert("RGB")
    s = min(im.size)
    l, t = (im.width - s) // 2, max(0, (im.height - s) // 4)          # keep the face: bias to upper part
    t = min(t, im.height - s)
    return im.crop((l, t, l + s, t + s))


def draw_photo(base, level=0, size=AV):
    """Circle picture with a ring that grows/glows with the voice (level 0..7)."""
    from PIL import Image, ImageDraw
    sc = 1.0 + 0.012 * level
    inner = int((size - 40) * sc)
    pic = base.resize((inner, inner), Image.LANCZOS)
    mask = Image.new("L", (inner * 2, inner * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, inner * 2 - 1, inner * 2 - 1], fill=255)
    mask = mask.resize((inner, inner), Image.LANCZOS)
    canvas = Image.new("RGBA", (size + 30, size + 30), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    cx = cy = (size + 30) // 2
    glow = 6 + level * 2
    r = inner // 2 + glow
    col = (255, 210 - level * 8, 60 + level * 20, 255)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
    canvas.paste(pic, (cx - inner // 2, cy - inner // 2), mask)
    return canvas


# ------------------------------------------------------------------ voice loudness
def envelope(ff, audio, fps=FPS):
    """List of loudness values 0..1, one per video frame."""
    p = subprocess.run([ff, "-v", "error", "-i", audio, "-f", "s16le", "-ac", "1", "-ar", "8000", "-"],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **_NOWIN)
    raw = p.stdout
    try:
        import numpy as np
        a = np.frombuffer(raw[: len(raw) // 2 * 2], dtype=np.int16).astype("float32") / 32768.0
        n = 8000 // fps
        k = len(a) // n
        vals = [float(np.sqrt(np.mean(a[i * n:(i + 1) * n] ** 2))) for i in range(k)]
    except Exception:
        import array
        a = array.array("h")
        a.frombytes(raw[: len(raw) // 2 * 2])
        n = 8000 // fps
        vals = []
        for i in range(len(a) // n):
            seg = a[i * n:(i + 1) * n]
            vals.append(math.sqrt(sum(v * v for v in seg) / len(seg)) / 32768.0)
    if not vals:
        return []
    top = sorted(vals)[int(len(vals) * 0.95)] or max(vals) or 1.0
    return [min(1.0, v / top) for v in vals]


# ------------------------------------------------------------------ render
def render_talking(ff, base_png, audio, out, total, look, project_folder, pad_audio=True, enc_args=None):
    """Make one scene clip: background image + talking avatar (bottom-right) + the audio."""
    from PIL import Image
    bg = Image.open(base_png).convert("RGB").resize((W, H))
    mode = look.get("avatar")
    photo = _photo_base(look, project_folder) if mode == "photo" else None
    levels = 6 if mode == "cartoon" else 8
    cache = {}

    def frame(level, blink):
        key = (level, blink)
        if key not in cache:
            av = draw_mascot(level, blink) if mode == "cartoon" else draw_photo(photo, level)
            f = bg.copy()
            f.paste(av, (W - av.width - 50, H - av.height - 40), av)
            cache[key] = f.tobytes()
        return cache[key]

    env = envelope(ff, audio)
    nframes = int(total * FPS) + 1
    cmd = [ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", audio,
           "-map", "0:v:0", "-map", "1:a:0", "-vf", "format=yuv420p"] + (enc_args or [])
    pr = subprocess.Popen(cmd + [out], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_NOWIN)
    try:
        for i in range(nframes):
            e = env[i] if i < len(env) else 0.0
            e = 0.0 if e < 0.12 else e
            level = min(levels - 1, int(e * levels)) if e > 0 else 0
            blink = (i % 50) in (0, 1)
            pr.stdin.write(frame(level, blink if mode == "cartoon" else False))
        pr.stdin.close()
        pr.wait()
    except BrokenPipeError:
        pass
    if pr.returncode not in (0, None):
        raise RuntimeError("ffmpeg failed while drawing the talking avatar.")
    return out


def thumbnail_avatar(look, project_folder):
    """Avatar picture for the thumbnail (mouth open / big ring) or None."""
    if not avatar_on(look):
        return None
    if look.get("avatar") == "cartoon":
        return draw_mascot(4, False, 520)
    return draw_photo(_photo_base(look, project_folder), 5, 520)
