"""
MAKE A CINEMATIC SCENE VIDEO FROM TEXT  ("a grand piano under an autumn tree at sunset, falling leaves, slow camera").

How it works (all on YOUR laptop, no money, nothing to download beyond the picture model you already have):
  1. A beautiful 16:9 picture is made from your text (the same local SDXL as make_image)  - or you give a picture/photo path.
  2. The picture is brought to life like a slow cinema shot: gentle camera push-in and drift, falling leaves / petals / snow /
     fireflies / dust (chosen from your words), drifting haze, breathing light, soft vignette.
  3. Your music is added (newest mp3 in data\\music, or a path you give) and an mp4 is saved in data\\videos\\.

Honest limits: this is "a living picture", NOT an AI model that invents new moving people/animals/objects. For real
AI motion (people walking, water flowing, ...) use the online engine (video_ai / fal.ai, costs money, needs your OK).
"""
import math
import os
import re
import shutil
import subprocess
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    from tools.registry import tool
except Exception:                                   # lets the engine be tested outside SuperAI
    def tool(*a, **k):
        return lambda f: f

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "videos")
MUSIC = os.path.join(ROOT, "data", "music")
W, H, FPS = 1280, 720, 30
_NOWIN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def _say(text):
    try:
        from core.runtime import runtime
        runtime.emit("progress", text)
    except Exception:
        pass


def _bar(pct, label, started):
    pct = max(0, min(100, int(pct)))
    el = int(time.time() - started)
    _say(f"🎬 {label}  [{'█' * (pct // 5)}{'░' * (20 - pct // 5)}] {pct}%  ({el // 60}:{el % 60:02d} elapsed)")


def _ffmpeg():
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        from tools import video_studio as V
        return V.ffmpeg_exe()
    except Exception:
        raise RuntimeError("ffmpeg was not found. Run Install_VideoStudio.bat once, then try again.")


def _vcodec():
    try:
        from tools import video_studio as V
        return V.vcodec()
    except Exception:
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "19"]


# ------------------------------------------------------------------ what falls / floats, chosen from the words
def pick_particles(text):
    t = (text or "").lower()
    if re.search(r"no (leaves|particles)|still", t):
        return "none"
    if re.search(r"snow|winter|blizzard", t):
        return "snow"
    if re.search(r"cherry|blossom|petal|sakura|spring", t):
        return "petals"
    if re.search(r"firefl|night|magic|stars?\b|sparkle", t):
        return "fireflies"
    if re.search(r"leaf|leaves|autumn|fall\b|tree|forest|wood", t):
        return "leaves"
    if re.search(r"dust|desert|sunbeam|ray|temple|room", t):
        return "dust"
    return "dust"


def _leaf_sprite(size, col):
    s = 4
    im = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size * s / 2
    pts = []
    for i in range(0, 41):
        a = i / 40 * 2 * math.pi
        r = c * 0.95
        x = c + math.cos(a) * r
        y = c + math.sin(a) * r * 0.46
        pts.append((x, y))
    d.polygon(pts, fill=col + (235,))
    d.line([(c * 0.12, c), (c * 1.9, c)], fill=tuple(int(v * 0.6) for v in col) + (255,), width=max(2, s))
    return im.resize((size, size), Image.LANCZOS)


def _make_sprites(kind, rng):
    sp = []
    if kind == "leaves":
        cols = [(214, 120, 28), (190, 80, 20), (232, 160, 45), (160, 70, 25), (206, 140, 40)]
        for c in cols:
            sp.append(_leaf_sprite(40, c))
    elif kind == "petals":
        for c in [(255, 190, 205), (255, 215, 225), (250, 170, 195)]:
            sp.append(_leaf_sprite(30, c))
    elif kind == "snow":
        for _ in range(3):
            im = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.ellipse([4, 4, 20, 20], fill=(255, 255, 255, 235))
            sp.append(im.filter(ImageFilter.GaussianBlur(1.2)))
    elif kind == "fireflies":
        im = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for k in range(10, 0, -1):
            r = 2 + k * 2
            d.ellipse([24 - r, 24 - r, 24 + r, 24 + r], fill=(255, 235, 140, int(255 * (1 - k / 11) ** 2)))
        sp.append(im)
    else:                                              # dust
        im = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for k in range(6, 0, -1):
            d.ellipse([10 - k * 1.5, 10 - k * 1.5, 10 + k * 1.5, 10 + k * 1.5], fill=(255, 240, 210, int(200 * (1 - k / 7) ** 2)))
        sp.append(im)
    return sp


class _Particles:
    def __init__(self, kind, seed=3):
        self.kind = kind
        r = np.random.default_rng(seed)
        self.sprites = _make_sprites(kind, r) if kind != "none" else []
        n = {"leaves": 70, "petals": 90, "snow": 160, "fireflies": 40, "dust": 90}.get(kind, 0)
        self.p = []
        for _ in range(n):
            z = r.uniform(0.25, 1.0)                    # 1.0 = close to the camera: bigger, faster, blurrier
            self.p.append(dict(x=r.uniform(-100, W + 100), y=r.uniform(-60, H), z=z, ph=r.uniform(0, 6.28),
                               sw=r.uniform(0.6, 1.6), rot=r.uniform(0, 360), rs=r.uniform(-90, 90),
                               sp=int(r.integers(0, max(1, len(self.sprites)))), vy=r.uniform(0.7, 1.3)))
        self.cache = {}

    def draw(self, canvas, t, dt_total):
        if self.kind == "none":
            return
        for q in self.p:
            z = q["z"]
            if self.kind == "fireflies":
                x = (q["x"] + 40 * math.sin(t * 0.5 * q["sw"] + q["ph"])) % W
                y = (q["y"] + 30 * math.cos(t * 0.4 * q["sw"] + q["ph"])) % H
                a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 2.2 + q["ph"]))
                spr = self.sprites[0].resize((int(48 * z * 0.9) + 8,) * 2)
                if a < 1:
                    alpha = spr.getchannel("A").point(lambda v, a=a: int(v * a))
                    spr.putalpha(alpha)
            else:
                if self.kind == "snow":
                    fall, side = 55 * z, 18 * z
                elif self.kind == "dust":
                    fall, side = 8 * z, 10 * z
                else:
                    fall, side = 70 * z * q["vy"], 55 * z
                y = (q["y"] + t * fall) % (H + 120) - 60
                x = (q["x"] + t * 22 * z + side * math.sin(t * q["sw"] + q["ph"])) % (W + 200) - 100
                base = self.sprites[q["sp"]]
                size = max(4, int(base.width * (0.35 + 1.3 * z * z)))
                if self.kind in ("leaves", "petals"):
                    ang = q["rot"] + t * q["rs"] + 40 * math.sin(t * 1.3 * q["sw"] + q["ph"])
                    key = (q["sp"], size, int(ang // 6))
                    spr = self.cache.get(key)
                    if spr is None:
                        spr = base.resize((size, size), Image.BILINEAR).rotate(ang, expand=True, resample=Image.BICUBIC)
                        if z > 0.8:
                            spr = spr.filter(ImageFilter.GaussianBlur(1.6))
                        if len(self.cache) > 4000:
                            self.cache.clear()
                        self.cache[key] = spr
                else:
                    spr = base.resize((size, size), Image.BILINEAR)
                a = 0.9 if self.kind != "dust" else 0.55
            canvas.alpha_composite(spr, (int(x - spr.width / 2), int(y - spr.height / 2))) if (
                0 <= x - spr.width / 2 < W - spr.width and 0 <= y - spr.height / 2 < H - spr.height) else None


def _haze(t, rng_seed=5):
    """A low, warm, slowly drifting fog layer (RGBA, small then enlarged)."""
    r = np.random.default_rng(rng_seed)
    base = r.random((9, 24)).astype(np.float32)
    return base


_HZ = _haze(0)


def _haze_layer(t, tint):
    sh = (t * 0.35) % 24
    idx = (np.arange(24) + sh)
    lo = np.floor(idx).astype(int) % 24
    hi = (lo + 1) % 24
    fr = (idx - np.floor(idx))[None, :]
    row = _HZ[:, lo] * (1 - fr) + _HZ[:, hi] * fr
    im = Image.fromarray((row * 255).astype(np.uint8)).resize((W, H // 2), Image.BICUBIC)
    a = np.asarray(im, dtype=np.float32) / 255.0
    yy = np.linspace(0, 1, H // 2)[:, None] ** 1.5                 # stronger toward the ground
    alpha = (a * 0.55 + 0.1) * yy * 150
    out = np.zeros((H // 2, W, 4), np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = tint
    out[..., 3] = alpha.clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


_VIG = None


def _vignette():
    global _VIG
    if _VIG is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        v = (1 - np.clip((d - 0.65) / 0.9, 0, 1) ** 1.6 * 0.38).astype(np.float32)
        _VIG = v[..., None]
    return _VIG


def _avg_tint(img):
    a = np.asarray(img.resize((16, 9)).convert("RGB"), dtype=np.float32)
    bottom = a[5:].reshape(-1, 3).mean(0)
    t = np.clip(bottom * 0.55 + np.array([120, 100, 85]) * 0.45, 0, 255)
    return tuple(int(v) for v in t)


def animate(image_path, out_mp4, seconds=12, particles="auto", prompt="", music=None, push=0.13, progress=True):
    t_start = time.time()
    seconds = int(max(4, min(60, seconds)))
    img = Image.open(image_path).convert("RGB")
    # fit to 16:9 with a little extra size for the camera move
    ar = W / H
    iw, ih = img.size
    if iw / ih > ar:
        nw = int(ih * ar); img = img.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
    else:
        nh = int(iw / ar); img = img.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
    big = img.resize((int(W * 1.5), int(H * 1.5)), Image.LANCZOS)
    kind = pick_particles(prompt) if particles in ("auto", "", None) else particles
    parts = _Particles(kind)
    tint = _avg_tint(img)
    vig = _vignette()
    n = seconds * FPS
    cmd = [_ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if music and os.path.exists(music):
        cmd += ["-i", music, "-af", f"afade=t=in:st=0:d=2,afade=t=out:st={max(0, seconds - 3)}:d=3", "-t", str(seconds), "-c:a", "aac", "-b:a", "192k"]
    cmd += _vcodec() + ["-pix_fmt", "yuv420p", "-movflags", "+faststart", out_mp4]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, **_NOWIN)
    try:
        for i in range(n):
            t = i / FPS
            k = i / max(1, n - 1)
            e = k * k * (3 - 2 * k) * 0.35 + k * 0.65            # gentle ease
            zoom = 1.0 + push * e
            cw, ch = W / zoom * 1.0, H / zoom * 1.0
            bw, bh = big.size
            # the crop window lives inside the 1.5x picture; drift slowly sideways
            cx = bw / 2 + math.sin(t * 0.18) * W * 0.03 + (k - 0.5) * W * 0.04
            cy = bh / 2 + (k - 0.5) * H * -0.03
            half_w, half_h = bw / zoom / 1.08 / 2, bh / zoom / 1.08 / 2
            cx = min(max(cx, half_w), bw - half_w); cy = min(max(cy, half_h), bh - half_h)
            box = (cx - half_w, cy - half_h, cx + half_w, cy + half_h)
            frame = big.resize((W, H), Image.BICUBIC, box=box).convert("RGBA")
            frame.alpha_composite(_haze_layer(t, tint), (0, H // 2))
            parts.draw(frame, t, n)
            arr = np.asarray(frame.convert("RGB"), dtype=np.float32)
            breathe = 1.0 + 0.025 * math.sin(t * 0.9) + 0.01 * math.sin(t * 2.3)
            arr = arr * vig * breathe
            fade = min(1.0, t / 1.2) * min(1.0, (seconds - t) / 1.2)
            arr = arr * fade
            p.stdin.write(arr.clip(0, 255).astype(np.uint8).tobytes())
            if progress and i % 15 == 0:
                _bar(10 + 88 * i / n, "Filming the scene", t_start)
        p.stdin.close()
        p.wait()
    except Exception:
        try:
            p.kill()
        except Exception:
            pass
        raise
    if p.returncode != 0:
        raise RuntimeError("ffmpeg could not write the video (exit %s)" % p.returncode)
    return out_mp4


def _newest_music():
    try:
        fs = [os.path.join(MUSIC, f) for f in os.listdir(MUSIC) if f.lower().endswith((".mp3", ".wav", ".m4a"))]
        return max(fs, key=os.path.getmtime) if fs else None
    except Exception:
        return None


@tool("Create a short CINEMATIC SCENE VIDEO (mp4) from a text description, like a stock-footage clip: slow camera, falling leaves/petals/snow/"
      "fireflies, haze, music. Use for 'make a video / animated scene / cinematic clip of ...'. It makes a picture first, then brings it to life; "
      "it does NOT invent moving people or animals. Describe place, light and mood in English. For a story with many shots use the movie tools instead.",
      {"prompt": ("string", "scene in detail, e.g. 'grand piano under a big autumn tree at sunset, golden light, falling leaves, soft haze'"),
       "seconds": ("integer", "length 4-60 s (default 12)"),
       "image": ("string", "optional: path of an existing picture/photo to animate instead of making a new one"),
       "music": ("string", "auto (newest mp3 in data\\music, default) | none | full path of an mp3"),
       "particles": ("string", "auto | leaves | petals | snow | fireflies | dust | none (default auto, chosen from the words)")})
def make_video(prompt, seconds=12, image="", music="auto", particles="auto"):
    prompt = (prompt or "").strip()
    if not prompt and not image:
        return "Tell me what the video scene should show."
    started = time.time()
    os.makedirs(OUT, exist_ok=True)
    name = re.sub(r"[^a-z0-9]+", "_", (prompt or "video").lower())[:40].strip("_") or "video"
    stamp = int(time.time())
    out = os.path.join(OUT, f"{name}_{stamp}.mp4")
    try:
        _bar(1, "Preparing", started)
        pic = (image or "").strip().strip('"')
        if pic and not os.path.exists(pic):
            return f"I cannot find that picture: {pic}"
        if not pic:
            from tools import image_gen as G
            if not G.local_ready():
                return ("The local picture model is not installed yet. Tell Rehan: run D:\\SuperAI\\Install_ImageAI.bat once, "
                        "or give me a picture path in 'image'.")
            _bar(3, "Painting the first picture (about 1-2 minutes)", started)
            pic = os.path.join(G.OUT, f"scene_{stamp}.png")
            os.makedirs(G.OUT, exist_ok=True)
            w, h, _ = G.SIZES["wide"]
            G._local_batch(G._enrich(prompt), w, h, [pic], [stamp % 100000])
        _bar(10, "Picture ready", started)
        mus = None
        m = (music or "auto").strip().strip('"')
        if m.lower() == "auto":
            mus = _newest_music()
        elif m.lower() != "none":
            mus = m if os.path.exists(m) else None
        animate(pic, out, seconds=seconds, particles=particles, prompt=prompt, music=mus)
    except Exception as e:
        try:
            from tools import image_gen as G
            G._log("make_video failed: " + repr(e))
        except Exception:
            pass
        return ("I could NOT make the video. Tell Rehan this exact error (do not guess another cause): "
                f"{type(e).__name__}: {str(e)[:300]}")
    _bar(100, "Done", started)
    try:
        os.startfile(out)
    except Exception:
        pass
    return (f"Video saved: {out}  ({int(seconds)} s, 1280x720 mp4, "
            f"music: {os.path.basename(mus) if mus else 'none'}). It is a living-picture scene (camera move + falling particles), not AI-invented motion. "
            "If you publish it, say the picture is AI-generated.")


if __name__ == "__main__":
    import sys
    animate(sys.argv[1], sys.argv[2], seconds=int(sys.argv[3]) if len(sys.argv) > 3 else 6, prompt=sys.argv[4] if len(sys.argv) > 4 else "autumn leaves",
            music=sys.argv[5] if len(sys.argv) > 5 else None)
