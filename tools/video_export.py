"""
SEND TO PRO EDITOR - packs a Video Studio / Story Short project so DaVinci Resolve (free), Kdenlive, Shotcut or CapCut
can open it and you finish it there with real colour grading, effects and sound.

Creates  <project>/editor_pack/  with
    01_scene.mp4 ...        every clip in order (numbered), copied
    music.mp3               your music (if any)
    subtitles.srt           captions (Video Studio projects)
    timeline.fcpxml         timeline for DaVinci Resolve  (File > Import > Timeline > FCPXML)
    timeline.edl            plain edit list (fallback, most editors read it)
    README.txt              the 3-step import instructions
Nothing is uploaded anywhere. The FCPXML/EDL were written to the public formats but not tested in every editor version;
if an import complains, just drag the numbered clips from the folder into the editor - they are already in order.
"""
import os
import shutil
import subprocess
import urllib.parse
from xml.sax.saxutils import quoteattr

from tools import video_studio as V

EDITORS = [
    ("DaVinci Resolve", [r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe"]),
    ("Kdenlive", [r"C:\Program Files\kdenlive\bin\kdenlive.exe", r"C:\Program Files\Kdenlive\bin\kdenlive.exe"]),
    ("Shotcut", [r"C:\Program Files\Shotcut\shotcut.exe"]),
]
FPS = 30


def find_editors():
    out = []
    for name, paths in EDITORS:
        for p in paths:
            if os.path.exists(p):
                out.append((name, p))
                break
    return out


def _frames(sec):
    return max(1, int(round(sec * FPS)))


def _uri(path):
    p = os.path.abspath(path).replace("\\", "/")
    return "file:///" + urllib.parse.quote(p.lstrip("/"), safe="/:")


def _tc(frames):
    h, r = divmod(frames, FPS * 3600)
    m, r = divmod(r, FPS * 60)
    s, f = divmod(r, FPS)
    return f"{h + 1:02d}:{m:02d}:{s:02d}:{f:02d}"        # record side starts at 01:00:00:00


def _tc0(frames):
    h, r = divmod(frames, FPS * 3600)
    m, r = divmod(r, FPS * 60)
    s, f = divmod(r, FPS)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def _collect(project):
    """Return (list of (path, has_audio), music_path or None, srt or None, width, height, kind)."""
    p = V.project_dir(project)
    clips_dir = os.path.join(p, "clips")
    short_dir = os.path.join(p, "short")
    if os.path.isdir(os.path.join(short_dir, "tmp")) and os.path.exists(os.path.join(short_dir, "story.json")):
        from tools import video_shorts as S
        d = S.load_story(project)
        items = []
        for i in range(1, len(d["shots"]) + 1):
            f = S._find_shot(short_dir, i)
            if f and f.lower().endswith(S.VEXT):
                items.append((f, False))
        music = next((os.path.join(short_dir, "music" + e) for e in (".mp3", ".wav", ".m4a")
                      if os.path.exists(os.path.join(short_dir, "music" + e))), None)
        wide = os.path.exists(os.path.join(short_dir, "movie_final.mp4")) and not os.path.exists(
            os.path.join(short_dir, "short_final.mp4"))
        return items, music, None, (1920, 1080) if wide else (1080, 1920), "story"
    items = []
    if os.path.isdir(clips_dir):
        for f in sorted(os.listdir(clips_dir)):
            if f.startswith("scene_") and f.endswith(".mp4"):
                items.append((os.path.join(clips_dir, f), True))
    srt = os.path.join(p, "final.srt")
    return items, None, srt if os.path.exists(srt) else None, (1920, 1080), "video"


def export_pack(project):
    items, music, srt, (w, h), kind = _collect(project)
    if not items:
        raise RuntimeError("Nothing to export yet. Build the video (or make the shot clips) first.")
    p = V.project_dir(project)
    pack = os.path.join(p, "editor_pack")
    shutil.rmtree(pack, ignore_errors=True)
    os.makedirs(pack, exist_ok=True)
    rows, t = [], 0
    for n, (src, aud) in enumerate(items, 1):
        dst = os.path.join(pack, f"{n:02d}_{os.path.basename(src)}")
        shutil.copy2(src, dst)
        fr = _frames(V.duration(dst))
        rows.append({"path": dst, "name": os.path.splitext(os.path.basename(dst))[0], "fr": fr, "off": t, "aud": aud})
        t += fr
    total = t
    mus = None
    if music:
        mus = os.path.join(pack, "music" + os.path.splitext(music)[1])
        shutil.copy2(music, mus)
    if srt:
        shutil.copy2(srt, os.path.join(pack, "subtitles.srt"))

    # ---- FCPXML 1.9 (DaVinci Resolve)
    x = ['<?xml version="1.0" encoding="UTF-8"?>', '<!DOCTYPE fcpxml>', '<fcpxml version="1.9">', "  <resources>",
         f'    <format id="r1" frameDuration="1/{FPS}s" width="{w}" height="{h}" '
         'colorSpace="1-1-1 (Rec. 709)"/>']
    for i, r in enumerate(rows, 2):
        x.append(f'    <asset id="r{i}" name={quoteattr(r["name"])} src={quoteattr(_uri(r["path"]))} start="0s" '
                 f'duration="{r["fr"]}/{FPS}s" hasVideo="1" format="r1"'
                 + (' hasAudio="1" audioSources="1" audioChannels="2" audioRate="44100"' if r["aud"] else "") + "/>")
    mid = len(rows) + 2
    if mus:
        x.append(f'    <asset id="r{mid}" name="music" src={quoteattr(_uri(mus))} start="0s" duration="{total}/{FPS}s" '
                 'hasAudio="1" audioSources="1" audioChannels="2" audioRate="44100"/>')
    x += ["  </resources>", "  <library>", f'    <event name={quoteattr(project)}>',
          f'      <project name={quoteattr(project)}>',
          f'        <sequence format="r1" duration="{total}/{FPS}s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">',
          "          <spine>"]
    for i, r in enumerate(rows, 2):
        x.append(f'            <asset-clip ref="r{i}" offset="{r["off"]}/{FPS}s" name={quoteattr(r["name"])} start="0s" '
                 f'duration="{r["fr"]}/{FPS}s" format="r1" tcFormat="NDF">')
        if mus and i == 2:
            x.append(f'              <asset-clip ref="r{mid}" lane="-1" offset="0s" name="music" start="0s" '
                      f'duration="{total}/{FPS}s"/>')
        x.append("            </asset-clip>")
    x += ["          </spine>", "        </sequence>", "      </project>", "    </event>", "  </library>", "</fcpxml>"]
    with open(os.path.join(pack, "timeline.fcpxml"), "w", encoding="utf-8") as f:
        f.write("\n".join(x))

    # ---- EDL (CMX 3600)
    e = [f"TITLE: {project}", "FCM: NON-DROP FRAME", ""]
    n = 1
    for r in rows:
        a, b = _tc0(0), _tc0(r["fr"])
        ra, rb = _tc(r["off"]), _tc(r["off"] + r["fr"])
        e += [f"{n:03d}  AX       V     C        {a} {b} {ra} {rb}",
              f"* FROM CLIP NAME: {os.path.basename(r['path'])}"]
        n += 1
        if r["aud"]:
            e += [f"{n:03d}  AX       AA    C        {a} {b} {ra} {rb}",
                  f"* FROM CLIP NAME: {os.path.basename(r['path'])}"]
            n += 1
    with open(os.path.join(pack, "timeline.edl"), "w", encoding="utf-8") as f:
        f.write("\n".join(e) + "\n")

    with open(os.path.join(pack, "README.txt"), "w", encoding="utf-8") as f:
        f.write(
            "OPEN IN A PRO EDITOR\n\n"
            "DaVinci Resolve (free, blackmagicdesign.com):  File > Import > Timeline > pick timeline.fcpxml.\n"
            "   If it says media is offline, right-click the clips > Relink, and choose this folder.\n"
            "Kdenlive / Shotcut / CapCut: drag the numbered clips into the timeline (already in order),\n"
            "   add music.mp3 under them and load subtitles.srt (Kdenlive: Project > Subtitles).\n"
            "EDL fallback: File > Import > Timeline > timeline.edl, then relink clips to this folder.\n\n"
            "Polish ideas: colour grade, crossfades, sound effects, a louder voice, a clean intro and outro.\n"
            "Then export 1080p (or 4K) H.264. Your RTX card makes the export fast.\n"
            "Remember: answer YouTube's 'altered or synthetic content' question honestly if AI made any part.\n")
    return pack, len(rows), total / FPS


def open_pack(project, editor=None):
    pack, n, secs = export_pack(project)
    try:
        os.startfile(pack)
    except Exception:
        pass
    eds = find_editors()
    started = None
    for name, path in eds:
        if editor in (None, name):
            try:
                subprocess.Popen([path], **V._NOWIN)
                started = name
            except Exception:
                pass
            break
    return pack, n, secs, started, [x[0] for x in eds]
