"""
VIDEO STUDIO - helps you make English YouTube videos faster. YOU stay the author.

  1. write_script   topic -> draft script (title, description, tags, scenes). You EDIT it (that is the "original value").
  2. make_voice     narration per scene with free Microsoft neural voices (edge-tts, needs internet), or your own recording.
  3. make_slides    a clean 1920x1080 slide per scene (big text) - or your OWN screen recording / picture per scene.
  4. build_video    voice + visuals -> final.mp4 and subtitles (final.srt) with ffmpeg.
  5. make_thumbnail 1280x720 thumbnail.
  6. package        upload.txt: title, description, tags, checklist. You upload it yourself as PRIVATE first.

HONEST RULES (YouTube, 2025-2026): channels made of mass-produced, templated AI videos with no original value are
demonetized. Videos that teach something real, with YOUR screen recordings / voice / opinion, are fine. So this tool
never uploads anything by itself, and it warns you when a video is 100% templated.

Project folder:  <SuperAI data>/video/<project>/
    script.json, audio/scene_01.mp3 ..., slides/scene_01.png ..., media/scene_01.mp4|png|jpg (YOUR files, optional),
    final.mp4, final.srt, thumbnail.png, upload.txt
Put your own screen recording for scene 3 as  media/scene_03.mp4  (or .png / .jpg)  and it replaces the slide.
Put your own voice for scene 3 as  audio/scene_03.mp3 (or .wav / .m4a)  and the AI voice is skipped for that scene.
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys

from tools.registry import tool

VOICES = ["en-US-AndrewNeural", "en-US-AriaNeural", "en-US-GuyNeural", "en-GB-RyanNeural", "en-GB-SoniaNeural",
          "en-IN-NeerjaNeural", "en-IN-PrabhatNeural"]
W, H = 1920, 1080
MEDIA_EXT = (".mp4", ".mov", ".mkv", ".webm", ".png", ".jpg", ".jpeg")
AUDIO_EXT = (".mp3", ".wav", ".m4a")
VF = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=yuv420p"
_NOWIN = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


# ------------------------------------------------------------------ paths
def root_dir():
    try:
        from core.config import DATA_DIR
        base = DATA_DIR
    except Exception:
        base = os.path.join(os.path.expanduser("~"), "SuperAI_data")
    p = os.path.join(base, "video")
    os.makedirs(p, exist_ok=True)
    return p


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "video").lower()).strip("-")
    return (s or "video")[:50]


def project_dir(name):
    p = os.path.join(root_dir(), slug(name) if not os.path.isdir(os.path.join(root_dir(), name)) else name)
    for sub in ("audio", "slides", "media", "clips"):
        os.makedirs(os.path.join(p, sub), exist_ok=True)
    return p


def _find(folder, stem, exts):
    for e in exts:
        f = os.path.join(folder, stem + e)
        if os.path.exists(f):
            return f
    return None


def _say(msg):
    try:
        from core.runtime import runtime
        runtime.emit("status", msg)
    except Exception:
        pass


# ------------------------------------------------------------------ script
def load_script(project):
    with open(os.path.join(project_dir(project), "script.json"), encoding="utf-8") as f:
        return json.load(f)


def save_script(project, data):
    p = project_dir(project)
    with open(os.path.join(p, "script.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    with open(os.path.join(p, "script.txt"), "w", encoding="utf-8") as f:
        f.write(script_to_text(data))


def script_to_text(d):
    out = [f"TITLE: {d.get('title','')}", f"DESCRIPTION: {d.get('description','')}",
           f"TAGS: {', '.join(d.get('tags', []))}", ""]
    for i, s in enumerate(d.get("scenes", []), 1):
        out += [f"--- scene {i}", f"SCREEN: {s.get('screen','')}", f"SAY: {s.get('say','')}"]
        if s.get("hint"):
            out.append(f"HINT: {s['hint']}")
        out.append("")
    return "\n".join(out)


def text_to_script(text, base=None):
    """Editable text -> script dict (keeps anything we do not parse from `base`)."""
    d = dict(base or {})
    d["scenes"] = []
    cur = None
    for raw in (text or "").splitlines():
        ln = raw.rstrip()
        m = re.match(r"^(TITLE|DESCRIPTION|TAGS|SCREEN|SAY|HINT):\s*(.*)$", ln)
        if re.match(r"^---\s*scene", ln, re.I):
            cur = {"screen": "", "say": "", "hint": ""}
            d["scenes"].append(cur)
        elif m:
            k, v = m.group(1), m.group(2)
            if k == "TITLE":
                d["title"] = v.strip()
            elif k == "DESCRIPTION":
                d["description"] = v.strip()
            elif k == "TAGS":
                d["tags"] = [t.strip() for t in v.split(",") if t.strip()]
            elif cur is not None:
                cur[k.lower()] = v.strip()
        elif cur is not None and ln.strip() and cur.get("say") is not None:
            cur["say"] = (cur["say"] + " " + ln.strip()).strip()      # continuation line of SAY
    d["scenes"] = [s for s in d["scenes"] if s.get("say")]
    return d


def write_script(topic, minutes=5, audience="complete beginners", style="clear, friendly teacher, no hype"):
    """Ask the AI brain for a DRAFT script. Returns (project_name, script_dict). Raises if the brain is offline."""
    from core.llm import main_brain, strip_think
    minutes = max(1, min(int(minutes or 5), 20))
    n_scenes = max(4, int(minutes * 4))
    words = minutes * 140
    sysmsg = (
        "You write YouTube tutorial scripts in English for a real person who will edit them and record screen "
        "footage. Rules: be accurate - if you are not sure of a fact or a menu name, leave it out or say 'check your "
        "version'. Never invent statistics, quotes or news. No clickbait lies. Natural spoken sentences, no markdown. "
        f"Audience: {audience}. Style: {style}. Total about {words} words of narration in about {n_scenes} scenes. "
        "Reply with ONLY JSON: {\"title\":\"<=70 chars, honest\",\"description\":\"2-3 sentences\","
        "\"tags\":[\"8-12 tags\"],\"scenes\":[{\"screen\":\"<=8 words shown big on screen\","
        "\"say\":\"30-50 spoken words\",\"hint\":\"what REAL screen recording the author should show here, or empty\"}]}. "
        "The first scene hooks the viewer honestly, the last scene summarises and asks one question for comments.")
    r = main_brain().chat([{"role": "system", "content": sysmsg},
                           {"role": "user", "content": f"Topic: {topic}"}])
    raw = strip_think(r.get("content", "") or "")
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise RuntimeError("The AI did not return a script. Try again or use a bigger brain (Cloud).")
    d = json.loads(m.group(0))
    d["scenes"] = [s for s in d.get("scenes", []) if str(s.get("say", "")).strip()]
    if not d["scenes"]:
        raise RuntimeError("The script came back empty. Try again.")
    d["topic"], d["edited"] = topic, False
    name = slug(d.get("title") or topic)
    save_script(name, d)
    return name, d


# ------------------------------------------------------------------ ffmpeg helpers
def ffmpeg_exe():
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise RuntimeError("ffmpeg was not found. Run Install_VideoStudio.bat once (it installs it), then try again.")


_VC = None


def vcodec():
    """Video encoder args: NVIDIA RTX (NVENC) or Intel (QSV) if ffmpeg can really use them, else CPU libx264."""
    global _VC
    if _VC is not None:
        return list(_VC)
    cpu = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
    cands = [] if os.environ.get("VS_NO_GPU") else [
        ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "0"]),
        ("h264_qsv", ["-c:v", "h264_qsv", "-global_quality", "21"])]
    _VC = cpu
    try:
        ff = ffmpeg_exe()
        for name, args in cands:
            r = subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=640x360:d=0.3",
                                "-pix_fmt", "yuv420p"] + args + ["-f", "null", "-"], capture_output=True, **_NOWIN)
            if r.returncode == 0:
                _VC = args
                break
    except Exception:
        pass
    return list(_VC)


def vcodec_name():
    return {"h264_nvenc": "NVIDIA RTX (NVENC)", "h264_qsv": "Intel (QSV)"}.get(vcodec()[1], "CPU (libx264)")


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, **_NOWIN)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + (r.stderr or "")[-400:])
    return r


def duration(path):
    r = subprocess.run([ffmpeg_exe(), "-i", path], capture_output=True, text=True, **_NOWIN)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", r.stderr or "")
    if not m:
        raise RuntimeError(f"cannot read the length of {os.path.basename(path)}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


# ------------------------------------------------------------------ voice
def make_voice(project, voice=None, force=False):
    p = project_dir(project)
    d = load_script(project)
    voice = voice or d.get("voice") or VOICES[0]
    import edge_tts
    todo = []
    for i, s in enumerate(d["scenes"], 1):
        stem = f"scene_{i:02d}"
        if _find(os.path.join(p, "audio"), stem, AUDIO_EXT) and not force:
            continue                                             # your own recording (or already made)
        todo.append((stem, s["say"]))

    async def go():
        for stem, text in todo:
            _say(f"Voice: {stem} ({voice})")
            await edge_tts.Communicate(text, voice).save(os.path.join(p, "audio", stem + ".mp3"))
    if todo:
        asyncio.run(go())
    d["voice"] = voice
    save_script(project, d)
    return len(todo)


# ------------------------------------------------------------------ slides + thumbnail
def _font(size):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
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


def _gradient(w, h, top, bottom):
    from PIL import Image
    img = Image.new("RGB", (w, h), top)
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        for x in range(w):
            px[x, y] = c
    return img


def make_slide(text, number, total, out, channel="", look=None):
    from PIL import ImageDraw
    from tools import video_avatar as A
    look = look or {}
    if look.get("style") == "cartoon":
        return A.cartoon_slide(text, number, total, out, A.avatar_on(look), channel)
    img = _gradient(W, H, (14, 20, 38), (30, 42, 74))
    dr = ImageDraw.Draw(img)
    aw, ox = (W - 900, 80) if A.avatar_on(look) else (W - 280, 140)
    size = 120
    while size > 56:
        f = _font(size)
        lines = _wrap(dr, text or " ", f, aw - 80)
        if len(lines) * size * 1.2 <= H - 420:
            break
        size -= 8
    f = _font(size)
    y = (H - len(lines) * int(size * 1.2)) // 2
    for ln in lines:
        tw = dr.textlength(ln, font=f)
        dr.text((ox + (aw - tw) / 2, y), ln, font=f, fill=(255, 255, 255))
        y += int(size * 1.2)
    small = _font(34)
    dr.text((80, H - 80), channel or "", font=small, fill=(150, 165, 200))
    tag = f"{number}/{total}"
    dr.text((W - 80 - dr.textlength(tag, font=small), H - 80), tag, font=small, fill=(150, 165, 200))
    img.save(out)


def make_slides(project, channel=""):
    p = project_dir(project)
    d = load_script(project)
    n = len(d["scenes"])
    look = d.get("look") or {}
    for i, s in enumerate(d["scenes"], 1):
        make_slide(s.get("screen") or "", i, n, os.path.join(p, "slides", f"scene_{i:02d}.png"), channel, look)
    return n


def make_thumbnail(project):
    from PIL import ImageDraw
    p = project_dir(project)
    d = load_script(project)
    title = (d.get("title") or "").upper()
    short = " ".join(title.split()[:6])
    img = _gradient(1280, 720, (20, 30, 60), (8, 12, 26))
    dr = ImageDraw.Draw(img)
    f = _font(110)
    tw_max = 760 if (d.get("look") or {}).get("avatar") in ("cartoon", "photo") else 1100
    lines = _wrap(dr, short, f, tw_max)
    while len(lines) > 3 or (f.size > 50 and any(dr.textlength(x, font=f) > tw_max for x in lines)):
        f = _font(f.size - 10)
        lines = _wrap(dr, short, f, tw_max)
    y = (720 - len(lines) * int(f.size * 1.15)) // 2
    for ln in lines:
        tw = dr.textlength(ln, font=f)
        x = (tw_max - tw) / 2 + (40 if tw_max < 1100 else 90)
        dr.text((x + 5, y + 5), ln, font=f, fill=(0, 0, 0))
        dr.text((x, y), ln, font=f, fill=(255, 220, 60))
        y += int(f.size * 1.15)
    try:
        from tools import video_avatar as A
        av = A.thumbnail_avatar(d.get("look") or {}, p)
        if av is not None:
            av = av.resize((int(av.width * 0.95), int(av.height * 0.95)))
            img.paste(av, (1280 - av.width - 20, 720 - av.height - 10), av)
    except Exception as e:
        _say(f"Thumbnail avatar skipped: {e}")
    out = os.path.join(p, "thumbnail.png")
    img.save(out)
    return out


# ------------------------------------------------------------------ build
def _srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_video(project):
    ff = ffmpeg_exe()
    p = project_dir(project)
    d = load_script(project)
    scenes = d["scenes"]
    clips, srt, t0, own_media = [], [], 0.0, 0
    for i, s in enumerate(scenes, 1):
        stem = f"scene_{i:02d}"
        aud = _find(os.path.join(p, "audio"), stem, AUDIO_EXT)
        if not aud:
            raise RuntimeError(f"No audio for scene {i}. Make the voice first (or put your own recording in audio/{stem}.mp3).")
        media = _find(os.path.join(p, "media"), stem, MEDIA_EXT)
        d_aud = duration(aud)
        total = d_aud + 0.5
        out = os.path.join(p, "clips", stem + ".mp4")
        _say(f"Building scene {i}/{len(scenes)}")
        enc = vcodec() + ["-r", "30", "-c:a", "aac", "-b:a", "160k",
               "-ar", "44100", "-ac", "2", "-t", f"{total:.2f}", "-af", "apad=pad_dur=0.5", "-movflags", "+faststart", out]
        if media and media.lower().endswith((".mp4", ".mov", ".mkv", ".webm")):
            own_media += 1
            _run([ff, "-y", "-stream_loop", "-1", "-i", media, "-i", aud, "-map", "0:v:0", "-map", "1:a:0", "-vf", VF] + enc)
        else:
            img = media if media else os.path.join(p, "slides", stem + ".png")
            if media:
                own_media += 1
            if not os.path.exists(img):
                make_slides(project)
            from tools import video_avatar as A
            look = A.get_look(d)
            if A.avatar_on(look):
                _say(f"Scene {i}: drawing the talking {look['avatar']} avatar")
                A.render_talking(ff, img, aud, out, total, look, p,
                                 enc_args=enc[:-1])
            else:
                _run([ff, "-y", "-loop", "1", "-i", img, "-i", aud, "-map", "0:v:0", "-map", "1:a:0", "-vf", VF] + enc)
        clips.append(out)
        # captions: one cue per sentence, timed by length
        sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", s["say"]) if x.strip()] or [s["say"]]
        chars = sum(len(x) for x in sents) or 1
        t = t0
        for x in sents:
            dur = d_aud * len(x) / chars
            srt.append((t, t + dur, x))
            t += dur
        t0 += total
    lst = os.path.join(p, "clips", "list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for c in clips:
            f.write("file '" + c.replace("\\", "/").replace("'", "'\\''") + "'\n")
    final = os.path.join(p, "final.mp4")
    _say("Joining scenes")
    _run([ff, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", final])
    with open(os.path.join(p, "final.srt"), "w", encoding="utf-8") as f:
        for k, (a, b, x) in enumerate(srt, 1):
            f.write(f"{k}\n{_srt_time(a)} --> {_srt_time(b)}\n{x}\n\n")
    d["own_media"], d["built"] = own_media, True
    save_script(project, d)
    return final


# ------------------------------------------------------------------ checklist + upload package
def checklist(project):
    p = project_dir(project)
    d = load_script(project)
    n = len(d["scenes"])
    own_media = sum(1 for i in range(1, n + 1) if _find(os.path.join(p, "media"), f"scene_{i:02d}", MEDIA_EXT))
    own_voice = sum(1 for i in range(1, n + 1)
                    if (f := _find(os.path.join(p, "audio"), f"scene_{i:02d}", AUDIO_EXT)) and not f.endswith(".mp3"))
    words = sum(len(s["say"].split()) for s in d["scenes"])
    warn, ok = [], []
    if own_media == 0:
        warn.append("100% templated slides + AI voice. YouTube may treat this as mass-produced 'inauthentic' content and "
                    "refuse or remove monetization. Add YOUR screen recordings or pictures (media/scene_XX.mp4) to the "
                    "scenes that need them.")
    else:
        ok.append(f"Your own footage/pictures in {own_media} of {n} scenes.")
    if not d.get("edited"):
        warn.append("You have not edited the script. Read it, fix mistakes, add your own experience and opinion.")
    else:
        ok.append("Script reviewed and edited by you.")
    look = d.get("look") or {}
    if look.get("avatar") == "photo":
        warn.append("Creator picture: use only YOUR OWN photo (or someone who agreed). The ring moves with the voice - it is not real lip-sync.")
    if look.get("style") == "cartoon" or look.get("avatar") == "cartoon":
        ok.append("Cartoon look: fine for explainers, but still add your own ideas/footage so it is not generic.")
    if words < 250:
        warn.append("Very short script - make sure the video really teaches something.")
    lines = ["BEFORE YOU UPLOAD"] + [f"  [ok]   {x}" for x in ok] + [f"  [WARN] {x}" for x in warn] + [
        "  [ ] Check every fact, menu name and number yourself (the AI can be wrong).",
        "  [ ] Use only music, clips and pictures you have the right to use.",
        "  [ ] In YouTube Studio answer the 'altered or synthetic content' question honestly (AI voice / AI visuals).",
        "  [ ] Upload as PRIVATE first, watch it fully, then publish.",
        "  [ ] No guarantee of views or money. Monetization needs the Partner Program thresholds."]
    return "\n".join(lines), bool(warn)


def package(project):
    p = project_dir(project)
    d = load_script(project)
    text, _ = checklist(project)
    body = (f"TITLE:\n{d.get('title','')}\n\nDESCRIPTION:\n{d.get('description','')}\n\n"
            f"TAGS:\n{', '.join(d.get('tags', []))}\n\nFILES:\n  video      {os.path.join(p, 'final.mp4')}\n"
            f"  subtitles  {os.path.join(p, 'final.srt')}\n  thumbnail  {os.path.join(p, 'thumbnail.png')}\n\n{text}\n\n"
            "Upload at https://studio.youtube.com  ->  Create  ->  Upload videos.\n")
    out = os.path.join(p, "upload.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write(body)
    return out, text


def make_all(project, voice=None, channel=""):
    """Voice -> slides -> video -> thumbnail -> upload package. Returns a text report."""
    n = make_voice(project, voice)
    make_slides(project, channel)
    final = build_video(project)
    make_thumbnail(project)
    pkg, check = package(project)
    mins = duration(final) / 60
    return (f"Video ready: {final}  ({mins:.1f} min, {n} new voice clips)\nSubtitles + thumbnail + upload.txt are in the same "
            f"folder:\n{os.path.dirname(final)}\n\n{check}")


# ------------------------------------------------------------------ AI tools
@tool("VIDEO STUDIO step 1: write a DRAFT YouTube script (English) for a topic. Saves a project you can edit and build.",
      {"topic": ("string", "what the video teaches, e.g. 'How to speed up a slow Windows 11 laptop'"),
       "minutes": ("integer", "target length in minutes (default 5)")})
def video_script(topic, minutes=5):
    name, d = write_script(topic, minutes)
    return (f"Draft script saved as project '{name}' ({len(d['scenes'])} scenes). Review and edit it in the Video Studio "
            f"window (🎬 Video Studio), then build it.\n\n" + script_to_text(d)[:3000])


@tool("VIDEO STUDIO step 2: build the video (voice + slides/your footage + subtitles + thumbnail + upload.txt) for a project.",
      {"project": ("string", "project name from video_script")})
def video_build(project):
    return make_all(project)
