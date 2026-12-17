"""
QUICK EDIT - photo + video editing that needs NO AI brain. Light, fast, offline.

Type a plain command like
    trim video.mp4 from 0:10 to 0:40
    make photo.jpg black and white
    resize pic.png 1080x1920
and it runs right away with Pillow / ffmpeg (your RTX card is used for video when available).
Only if the words are not understood does the AI brain get asked (the chat does that, not this file).

Files are NEVER overwritten: results are saved beside the original as  name_edit.ext  (name_edit2.ext ...).
"""
import os
import re
import subprocess
import sys

from tools.registry import tool
from tools import video_studio as V

PHOTO_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif")
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv", ".flv")
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")


class NoMatch(Exception):
    pass


def _out(path, suffix="_edit", ext=None):
    base, e = os.path.splitext(path)
    e = ext or e
    cand, n = f"{base}{suffix}{e}", 2
    while os.path.exists(cand):
        cand = f"{base}{suffix}{n}{e}"
        n += 1
    return cand


def _secs(t):
    """'90' '1:30' '0:01:30' '1m30s' '45s' -> seconds (float)."""
    t = str(t).strip().lower()
    m = re.fullmatch(r"(?:(\d+)h)?\s*(?:(\d+)m(?:in)?)?\s*(?:(\d+(?:\.\d+)?)s(?:ec)?)?", t)
    if m and any(m.groups()):
        h, mi, s = m.groups()
        return int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0)
    if ":" in t:
        parts = [float(x) for x in t.split(":")]
        sec = 0.0
        for x in parts:
            sec = sec * 60 + x
        return sec
    return float(t)


def _ff(args):
    return V._run([V.ffmpeg_exe(), "-y", "-loglevel", "error"] + args)


def _vtail(out, audio=True):
    return V.vcodec() + ["-pix_fmt", "yuv420p"] + (["-c:a", "aac", "-b:a", "192k"] if audio else ["-an"]) + ["-movflags", "+faststart", out]


# ================================================================== PHOTO
def _open(path):
    from PIL import Image, ImageOps
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def _save(im, path, ext=None, quality=92):
    out = _out(path, ext=ext)
    kw = {"quality": quality} if (ext or os.path.splitext(path)[1]).lower() in (".jpg", ".jpeg", ".webp") else {}
    im.save(out, **kw)
    return out


def photo_filter(path, name):
    from PIL import Image, ImageFilter, ImageOps, ImageEnhance
    im = _open(path)
    n = name.lower()
    if n in ("bw", "black and white", "grayscale", "gray", "greyscale"):
        im = ImageOps.grayscale(im).convert("RGB")
    elif n == "sepia":
        g = ImageOps.grayscale(im)
        im = ImageOps.colorize(g, (30, 15, 5), (255, 235, 200), mid=(150, 105, 70))
    elif n == "vintage":
        im = ImageEnhance.Color(im).enhance(0.7)
        im = ImageEnhance.Contrast(im).enhance(0.9)
        r, g, b = im.split()
        r = r.point(lambda v: min(255, v + 18)); b = b.point(lambda v: max(0, v - 14))
        im = Image.merge("RGB", (r, g, b))
    elif n == "blur":
        im = im.filter(ImageFilter.GaussianBlur(max(2, im.width // 200)))
    elif n == "sharpen":
        im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=180, threshold=2))
    elif n == "invert":
        im = ImageOps.invert(im)
    elif n in ("vivid", "colorful"):
        im = ImageEnhance.Color(im).enhance(1.5)
        im = ImageEnhance.Contrast(im).enhance(1.12)
    elif n in ("pencil", "sketch"):
        g = ImageOps.grayscale(im)
        im = ImageOps.invert(g.filter(ImageFilter.FIND_EDGES)).point(lambda v: 255 if v > 200 else v // 2).convert("RGB")
    elif n == "cartoon":
        from tools import video_avatar as A
        tmp = _out(path, "_cartoon_tmp", ".png")
        A.cartoonize(path, tmp)
        im = _open(tmp)
        os.remove(tmp)
    elif n in ("auto", "enhance", "fix"):
        im = ImageOps.autocontrast(im, cutoff=1)
        im = ImageEnhance.Color(im).enhance(1.12)
        im = ImageEnhance.Sharpness(im).enhance(1.3)
    else:
        raise NoMatch(name)
    return _save(im, path)


def photo_adjust(path, brightness=1.0, contrast=1.0, saturation=1.0, sharpness=1.0):
    from PIL import ImageEnhance
    im = _open(path)
    for cls, v in ((ImageEnhance.Brightness, brightness), (ImageEnhance.Contrast, contrast),
                   (ImageEnhance.Color, saturation), (ImageEnhance.Sharpness, sharpness)):
        if v != 1.0:
            im = cls(im).enhance(v)
    return _save(im, path)


def photo_resize(path, width=None, height=None):
    from PIL import Image
    im = _open(path)
    if width and height:
        size = (int(width), int(height))
        im = im.resize(size, Image.LANCZOS)
    elif width:
        im = im.resize((int(width), int(im.height * int(width) / im.width)), Image.LANCZOS)
    elif height:
        im = im.resize((int(im.width * int(height) / im.height), int(height)), Image.LANCZOS)
    return _save(im, path)


def photo_crop_ratio(path, ratio):
    a, b = [float(x) for x in ratio.split(":")]
    im = _open(path)
    target = a / b
    cur = im.width / im.height
    if cur > target:
        w = int(im.height * target); x = (im.width - w) // 2
        box = (x, 0, x + w, im.height)
    else:
        h = int(im.width / target); y = (im.height - h) // 3
        box = (0, y, im.width, y + h)
    return _save(im.crop(box), path)


def photo_rotate(path, degrees=90, flip=None):
    from PIL import ImageOps
    im = _open(path)
    if degrees:
        im = im.rotate(-degrees, expand=True)
    if flip == "h":
        im = ImageOps.mirror(im)
    elif flip == "v":
        im = ImageOps.flip(im)
    return _save(im, path)


def photo_convert(path, fmt):
    fmt = fmt.lower().lstrip(".")
    ext = {"jpeg": ".jpg", "jpg": ".jpg", "png": ".png", "webp": ".webp", "bmp": ".bmp", "tiff": ".tiff"}.get(fmt)
    if not ext:
        raise NoMatch(fmt)
    return _save(_open(path), path, ext=ext)


def photo_compress(path, max_kb=300):
    import io
    im = _open(path)
    out = _out(path, ext=".jpg")
    q = 90
    while q >= 30:
        b = io.BytesIO(); im.save(b, "JPEG", quality=q, optimize=True)
        if len(b.getvalue()) / 1024 <= max_kb:
            break
        q -= 8
    with open(out, "wb") as f:
        f.write(b.getvalue())
    return out


def photo_text(path, text, position="bottom"):
    from PIL import ImageDraw
    im = _open(path)
    d = ImageDraw.Draw(im)
    size = max(24, im.width // 14)
    f = V._font(size)
    while d.textlength(text, font=f) > im.width * 0.9 and size > 14:
        size -= 4
        f = V._font(size)
    tw = d.textlength(text, font=f)
    y = {"top": size // 2, "middle": (im.height - size) // 2}.get(position, im.height - size * 2)
    d.text(((im.width - tw) / 2, y), text, font=f, fill=(255, 255, 255), stroke_width=max(2, size // 12), stroke_fill=(0, 0, 0))
    return _save(im, path)


def photo_upscale(path, factor=2):
    from PIL import Image, ImageFilter
    im = _open(path)
    im = im.resize((im.width * factor, im.height * factor), Image.LANCZOS).filter(ImageFilter.UnsharpMask(2, 80, 2))
    return _save(im, path)


def photo_remove_bg(path):
    try:
        from rembg import remove
    except Exception:
        raise RuntimeError("Background removal needs one extra install:  .venv\\Scripts\\python.exe -m pip install rembg onnxruntime   "
                           "(it downloads a small model the first time). Then run the command again.")
    from PIL import Image
    out = _out(path, "_nobg", ".png")
    remove(Image.open(path)).save(out)
    return out


def photo_collage(paths, cols=None):
    from PIL import Image
    ims = [_open(p) for p in paths]
    cols = cols or (2 if len(ims) <= 4 else 3)
    rows = -(-len(ims) // cols)
    cell = 800
    sheet = Image.new("RGB", (cols * cell, rows * cell), (255, 255, 255))
    for i, im in enumerate(ims):
        im.thumbnail((cell - 20, cell - 20))
        sheet.paste(im, ((i % cols) * cell + (cell - im.width) // 2, (i // cols) * cell + (cell - im.height) // 2))
    out = _out(paths[0], "_collage")
    sheet.save(out, quality=92)
    return out


# ================================================================== VIDEO
def video_trim(path, start=0, end=None):
    out = _out(path)
    args = ["-ss", f"{start}"]
    if end is not None:
        args += ["-to", f"{end}"]
    _ff(args + ["-i", path] + _vtail(out))
    return out


def video_speed(path, factor=2.0):
    out = _out(path)
    f = float(factor)
    atempo = []
    x = f
    while x > 2.0:
        atempo.append("atempo=2.0"); x /= 2
    while x < 0.5:
        atempo.append("atempo=0.5"); x /= 0.5
    atempo.append(f"atempo={x:.3f}")
    if _has_audio(path):
        _ff(["-i", path, "-filter_complex", f"[0:v]setpts=PTS/{f}[v];[0:a]{','.join(atempo)}[a]", "-map", "[v]", "-map", "[a]"]
            + _vtail(out))
    else:
        _ff(["-i", path, "-vf", f"setpts=PTS/{f}"] + _vtail(out, audio=False))
    return out


def _has_audio(path):
    r = subprocess.run([V.ffmpeg_exe(), "-i", path], capture_output=True, text=True, **V._NOWIN)
    return "Audio:" in (r.stderr or "")


SIZES = {"vertical": (1080, 1920), "shorts": (1080, 1920), "9:16": (1080, 1920), "square": (1080, 1080), "1:1": (1080, 1080),
         "wide": (1920, 1080), "16:9": (1920, 1080), "1080p": (1920, 1080), "720p": (1280, 720), "4k": (3840, 2160)}


def video_resize(path, preset="1080p", fit="crop"):
    w, h = SIZES[preset.lower()]
    out = _out(path)
    if fit == "crop":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    else:
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
    _ff(["-i", path, "-vf", vf] + _vtail(out, _has_audio(path)))
    return out


def video_compress(path, crf=28):
    out = _out(path)
    _ff(["-i", path, "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p"]
        + (["-c:a", "aac", "-b:a", "128k"] if _has_audio(path) else ["-an"]) + ["-movflags", "+faststart", out])
    return out


def video_audio(path):
    out = _out(path, "_audio", ".mp3")
    _ff(["-i", path, "-vn", "-c:a", "libmp3lame", "-b:a", "192k", out])
    return out


def video_mute(path):
    out = _out(path)
    _ff(["-i", path, "-c:v", "copy", "-an", out])
    return out


def video_add_music(path, music, volume=0.35, keep_voice=True):
    out = _out(path)
    d = V.duration(path)
    if keep_voice and _has_audio(path):
        flt = f"[1:a]volume={volume},atrim=0:{d:.2f}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]"
    else:
        flt = f"[1:a]volume={volume if keep_voice else 1.0},atrim=0:{d:.2f}[a]"
    _ff(["-i", path, "-stream_loop", "-1", "-i", music, "-filter_complex", flt, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{d:.2f}", out])
    return out


def video_gif(path, width=640, fps=12):
    out = _out(path, "_edit", ".gif")
    _ff(["-i", path, "-vf", f"fps={fps},scale={width}:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse", out])
    return out


def video_reverse(path):
    out = _out(path)
    _ff(["-i", path, "-vf", "reverse"] + (["-af", "areverse"] if _has_audio(path) else []) + _vtail(out, _has_audio(path)))
    return out


def video_text(path, text, position="bottom"):
    out = _out(path)
    safe = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")
    y = {"top": "h*0.08", "middle": "(h-text_h)/2"}.get(position, "h*0.82")
    font = next((f for f in (r"C\:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
                 if os.path.exists(f.replace("\\:", ":"))), None)
    ff = f"fontfile='{font}':" if font else ""
    vf = f"drawtext={ff}text='{safe}':fontsize=h/14:fontcolor=white:borderw=4:bordercolor=black:x=(w-text_w)/2:y={y}"
    _ff(["-i", path, "-vf", vf] + _vtail(out, _has_audio(path)))
    return out


def video_fade(path, seconds=1.0):
    out = _out(path)
    d = V.duration(path)
    af = ["-af", f"afade=t=in:d={seconds},afade=t=out:st={max(0, d - seconds):.2f}:d={seconds}"] if _has_audio(path) else []
    _ff(["-i", path, "-vf", f"fade=t=in:d={seconds},fade=t=out:st={max(0, d - seconds):.2f}:d={seconds}"] + af + _vtail(out, _has_audio(path)))
    return out


def video_join(paths):
    out = _out(paths[0], "_joined")
    inputs, parts = [], []
    for i, p in enumerate(paths):
        inputs += ["-i", p]
        parts.append(f"[{i}:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[v{i}]")
        parts.append(f"[{i}:a]aresample=44100[a{i}]" if _has_audio(p) else f"anullsrc=r=44100:cl=stereo,atrim=0:{V.duration(p):.2f}[a{i}]")
    cat = "".join(f"[v{i}][a{i}]" for i in range(len(paths))) + f"concat=n={len(paths)}:v=1:a=1[v][a]"
    _ff(inputs + ["-filter_complex", ";".join(parts) + ";" + cat, "-map", "[v]", "-map", "[a]"] + _vtail(out))
    return out


def video_subs(path, srt):
    out = _out(path)
    s = srt.replace("\\", "/").replace(":", "\\:")
    _ff(["-i", path, "-vf", f"subtitles='{s}':force_style='Fontsize=22,Outline=2'"] + _vtail(out, _has_audio(path)))
    return out


def video_frame(path, at=0):
    out = _out(path, "_frame", ".png")
    _ff(["-ss", f"{at}", "-i", path, "-frames:v", "1", out])
    return out


def video_rotate(path, degrees=90):
    out = _out(path)
    vf = {90: "transpose=1", 270: "transpose=2", 180: "transpose=1,transpose=1"}[degrees % 360]
    _ff(["-i", path, "-vf", vf] + _vtail(out, _has_audio(path)))
    return out


# ================================================================== COMMAND ROUTER (no AI)
def _files_in(text, given):
    found = []
    for m in re.finditer(r'"([^"]+)"|\'([^\']+)\'|(\S+\.[A-Za-z0-9]{2,4})(?=\s|$)', text):
        cand = (m.group(1) or m.group(2) or m.group(3) or "").strip().strip(",")
        if cand and os.path.exists(cand) and os.path.isfile(cand):
            found.append(cand)
    out = list(dict.fromkeys(list(given or []) + found))
    return [f for f in out if os.path.exists(f)]


def _quoted(text):
    m = re.search(r'["\u201c]([^"\u201d]+)["\u201d]', text)
    return m.group(1) if m else None


def run_command(text, files=None):
    """Run one plain-English edit command. Returns a result string. Raises NoMatch if the words are not understood."""
    t = " " + text.lower() + " "
    fl = _files_in(text, files)
    vids = [f for f in fl if f.lower().endswith(VIDEO_EXT)]
    pics = [f for f in fl if f.lower().endswith(PHOTO_EXT)]
    auds = [f for f in fl if f.lower().endswith(AUDIO_EXT)]
    srts = [f for f in fl if f.lower().endswith(".srt")]
    outs = []

    def has(*w):
        return any(x in t for x in w)

    # ---- video
    if vids and not (pics and not has("video")):
        v = vids
        if has("join", "merge", "combine", "concat") and len(v) > 1:
            outs.append(video_join(v))
        else:
            for f in v:
                m = re.search(r"(?:from|start(?:ing)?(?: at)?)\s+([\d:.]+\s*(?:m|s|min|sec)?\w*)\s+(?:to|until|till|-)\s+([\d:.]+\s*(?:m|s|min|sec)?\w*)", t)
                first = re.search(r"first\s+(\d+(?:\.\d+)?)\s*(s|sec|seconds|m|min|minutes)", t)
                last = re.search(r"last\s+(\d+(?:\.\d+)?)\s*(s|sec|seconds|m|min|minutes)", t)
                if has("trim", "cut", "clip", "keep") and (m or first or last):
                    if m:
                        outs.append(video_trim(f, _secs(m.group(1).strip()), _secs(m.group(2).strip())))
                    elif first:
                        outs.append(video_trim(f, 0, float(first.group(1)) * (60 if first.group(2).startswith("m") else 1)))
                    else:
                        d = V.duration(f)
                        n = float(last.group(1)) * (60 if last.group(2).startswith("m") else 1)
                        outs.append(video_trim(f, max(0, d - n), d))
                elif has("slow motion", "slow down", "slowmo", "slow-mo"):
                    outs.append(video_speed(f, 0.5))
                elif re.search(r"(speed up|faster|speed)\s*(?:by|x)?\s*(\d+(?:\.\d+)?)", t) or has("speed up", "faster", "timelapse"):
                    mm = re.search(r"(\d+(?:\.\d+)?)\s*x|(?:speed up|faster|speed)\s*(?:by)?\s*(\d+(?:\.\d+)?)", t)
                    outs.append(video_speed(f, float((mm.group(1) or mm.group(2)) if mm else 2)))
                elif has("gif"):
                    outs.append(video_gif(f))
                elif has("extract audio", "get audio", "to mp3", "audio only", "save audio"):
                    outs.append(video_audio(f))
                elif has("mute", "remove audio", "remove sound", "no sound"):
                    outs.append(video_mute(f))
                elif has("add music", "background music", "put music", "add song") and auds:
                    outs.append(video_add_music(f, auds[0]))
                elif has("subtitle", "caption", "burn") and srts:
                    outs.append(video_subs(f, srts[0]))
                elif has("reverse", "backwards"):
                    outs.append(video_reverse(f))
                elif has("fade"):
                    outs.append(video_fade(f))
                elif has("frame", "screenshot", "thumbnail", "still"):
                    mm = re.search(r"(?:at|@)\s*([\d:.]+)", t)
                    outs.append(video_frame(f, _secs(mm.group(1)) if mm else 1))
                elif has("rotate", "turn"):
                    outs.append(video_rotate(f, 270 if has("left", "counter") else 180 if has("180", "upside") else 90))
                elif has("text", "title", "caption") and _quoted(text):
                    outs.append(video_text(f, _quoted(text), "top" if has("top") else "middle" if has("middle", "center") else "bottom"))
                elif has("compress", "smaller", "reduce size", "shrink"):
                    outs.append(video_compress(f))
                elif has("vertical", "shorts", "reel", "tiktok", "9:16", "portrait"):
                    outs.append(video_resize(f, "vertical", "pad" if has("pad", "bars", "no crop") else "crop"))
                elif has("square", "1:1", "instagram post"):
                    outs.append(video_resize(f, "square"))
                elif has("4k"):
                    outs.append(video_resize(f, "4k"))
                elif has("720p", "hd"):
                    outs.append(video_resize(f, "720p"))
                elif has("1080p", "full hd", "wide", "16:9", "landscape"):
                    outs.append(video_resize(f, "1080p", "pad" if has("pad", "bars") else "crop"))
                else:
                    raise NoMatch(text)
        return "Done:\n" + "\n".join(outs)

    # ---- photo
    if pics:
        if has("collage", "grid") and len(pics) > 1:
            return "Done:\n" + photo_collage(pics)
        for f in pics:
            if has("remove background", "remove bg", "no background", "transparent background", "cut out"):
                outs.append(photo_remove_bg(f)); continue
            mm = re.search(r"(\d{2,5})\s*[x\u00d7*]\s*(\d{2,5})", t)
            if has("resize", "scale", "make it", "size") and mm:
                outs.append(photo_resize(f, int(mm.group(1)), int(mm.group(2)))); continue
            mw = re.search(r"(?:width|wide)\s*(?:of|to|=)?\s*(\d{2,5})", t)
            mh = re.search(r"(?:height|tall)\s*(?:of|to|=)?\s*(\d{2,5})", t)
            if has("resize", "scale") and (mw or mh):
                outs.append(photo_resize(f, int(mw.group(1)) if mw else None, int(mh.group(1)) if mh else None)); continue
            mc = re.search(r"(\d{1,2}):(\d{1,2})", t)
            if has("crop", "ratio", "aspect") and mc:
                outs.append(photo_crop_ratio(f, f"{mc.group(1)}:{mc.group(2)}")); continue
            if has("square") and has("crop"):
                outs.append(photo_crop_ratio(f, "1:1")); continue
            if has("upscale", "enlarge", "bigger", "higher resolution"):
                mx = re.search(r"(\d)\s*x", t)
                outs.append(photo_upscale(f, int(mx.group(1)) if mx else 2)); continue
            if has("compress", "smaller file", "reduce size", "under"):
                mk = re.search(r"(\d+)\s*(kb|mb)", t)
                kb = int(mk.group(1)) * (1024 if mk and mk.group(2) == "mb" else 1) if mk else 300
                outs.append(photo_compress(f, kb)); continue
            mf = re.search(r"(?:convert|save|export|to|as)\s+(?:it\s+)?(?:to|as)?\s*(png|jpg|jpeg|webp|bmp|tiff)\b", t)
            if mf and has("convert", "save as", "export", "to png", "to jpg", "to webp", "to jpeg"):
                outs.append(photo_convert(f, mf.group(1))); continue
            if has("rotate", "turn"):
                outs.append(photo_rotate(f, 270 if has("left", "counter") else 180 if has("180", "upside") else 90)); continue
            if has("flip", "mirror"):
                outs.append(photo_rotate(f, 0, "v" if has("vertical", "upside") else "h")); continue
            if has("text", "write", "watermark", "caption") and _quoted(text):
                outs.append(photo_text(f, _quoted(text), "top" if has("top") else "middle" if has("middle", "center") else "bottom")); continue
            for kw, name in (("black and white", "bw"), ("grayscale", "bw"), ("greyscale", "bw"), ("b&w", "bw"), ("sepia", "sepia"),
                             ("vintage", "vintage"), ("old photo", "vintage"), ("blur", "blur"), ("sharpen", "sharpen"),
                             ("invert", "invert"), ("negative", "invert"), ("cartoon", "cartoon"), ("sketch", "pencil"),
                             ("pencil", "pencil"), ("vivid", "vivid"), ("colorful", "vivid"), ("enhance", "auto"),
                             ("auto fix", "auto"), ("improve", "auto"), ("fix photo", "auto")):
                if kw in t:
                    outs.append(photo_filter(f, name)); break
            else:
                b = c = s = 1.0
                if has("brighter", "brighten", "lighter"):
                    b = 1.25
                if has("darker", "darken"):
                    b = 0.8
                if has("more contrast", "contrast"):
                    c = 0.85 if has("less", "lower") else 1.25
                if has("saturat", "more color"):
                    s = 0.6 if has("less", "desaturate") else 1.4
                if (b, c, s) == (1.0, 1.0, 1.0):
                    raise NoMatch(text)
                outs.append(photo_adjust(f, b, c, s))
        return "Done:\n" + "\n".join(outs)
    raise NoMatch(text)


HELP = """QUICK EDIT examples (add the file by drag & drop or write its path in "quotes"):
  VIDEO   trim "C:\\clip.mp4" from 0:10 to 0:40      first 30 seconds     last 1 minute
          speed up 2x     slow motion     reverse     fade     mute     extract audio     make gif
          make vertical (shorts)     square     720p / 1080p / 4k     compress
          add music (add the mp3 too)     burn subtitles (add the .srt too)     text "Hello" top
          join / merge (add several videos)     frame at 0:05     rotate left
  PHOTO   black and white     sepia     vintage     blur     sharpen     cartoon     sketch     vivid     enhance
          brighter / darker / more contrast / more saturation     resize 1080x1920     crop 9:16     upscale 2x
          rotate     flip     compress under 300 kb     convert to png     text "My brand" bottom     collage
          remove background (needs: pip install rembg onnxruntime)
Results are saved beside the original as name_edit.ext - your files are never overwritten."""


@tool("QUICK EDIT: do a photo or video edit instantly with no AI thinking (trim, speed, vertical, gif, add music, subtitles, join, black and white, resize, crop, filters, compress, convert, text). Give the plain command and the file path(s).",
      {"command": ("string", "what to do, e.g. 'trim from 0:10 to 0:40' or 'make black and white'"),
       "files": ("array", "full path(s) of the photo/video/audio/srt files to use")})
def quick_edit(command, files=None):
    try:
        return run_command(command, files if isinstance(files, list) else ([files] if files else []))
    except NoMatch:
        return "I did not recognise that edit.\n\n" + HELP
