"""
STORY SHORT - vertical (9:16) cartoon-animal story Shorts, like "monkey makes a mess, white cat gets a sweet surprise".

How such videos are really made (SuperAI cannot draw animation itself - that needs an online AI video tool):
  1. write_story   idea -> story in ~7 shots, each with a copy-paste PROMPT for an AI image/video tool
                   (character looks are repeated in every prompt so the cat/monkey stay the same).
  2. YOU make the shot clips in a tool (Kling, Hailuo, Veo, Sora, Runway, Pika ... free tiers exist) and save them as
        <project>/short/shot_01.mp4   (or .png / .jpg)  shot_02 ...
  3. build_short   SuperAI joins the shots into one 1080x1920 video, burns big captions, adds your music/sfx, fades.
        Shots you have not made yet get a cartoon title card so you can preview the pacing.
  4. checklist     honest upload notes (AI disclosure, originality, monetization).

Music: put YOUR royalty-free track in <project>/short/music.mp3 (YouTube Audio Library is free).
Never copy another creator's video or characters - make your own original characters and story.
"""
import json
import os
import re
import subprocess
import sys

from tools.registry import tool
from tools import video_studio as V

SW, SH = 1080, 1920
VEXT = (".mp4", ".mov", ".mkv", ".webm")
IEXT = (".png", ".jpg", ".jpeg", ".webp")
_NOWIN = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def short_dir(project):
    p = os.path.join(V.project_dir(project), "short")
    os.makedirs(p, exist_ok=True)
    return p


def _story_path(project):
    return os.path.join(short_dir(project), "story.json")


def load_story(project):
    with open(_story_path(project), encoding="utf-8") as f:
        return json.load(f)


def save_story(project, d):
    with open(_story_path(project), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    with open(os.path.join(short_dir(project), "prompts.txt"), "w", encoding="utf-8") as f:
        f.write(prompts_text(d))


def story_to_text(d):
    out = [f"TITLE: {d.get('title','')}", f"DESCRIPTION: {d.get('description','')}",
           f"TAGS: {', '.join(d.get('tags', []))}", f"STYLE: {d.get('style','')}", ""]
    for c in d.get("characters", []):
        out.append(f"CHARACTER {c.get('name','')}: {c.get('look','')}")
    out.append("")
    for i, s in enumerate(d.get("shots", []), 1):
        out += [f"--- shot {i}", f"CAPTION: {s.get('caption','')}", f"PROMPT: {s.get('prompt','')}",
                f"SOUND: {s.get('sfx','')}", ""]
    return "\n".join(out)


def text_to_story(text, base=None):
    d = dict(base or {})
    d["characters"], d["shots"] = [], []
    cur = None
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"^(TITLE|DESCRIPTION|TAGS|STYLE)\s*:\s*(.*)$", line, re.I)
        if m and cur is None:
            k, v = m.group(1).lower(), m.group(2)
            d[k] = [t.strip() for t in v.split(",") if t.strip()] if k == "tags" else v
            continue
        m = re.match(r"^CHARACTER\s+(.+?)\s*:\s*(.*)$", line, re.I)
        if m:
            d["characters"].append({"name": m.group(1), "look": m.group(2)})
            continue
        if re.match(r"^-{2,}\s*shot", line, re.I):
            cur = {"caption": "", "prompt": "", "sfx": ""}
            d["shots"].append(cur)
            continue
        m = re.match(r"^(CAPTION|PROMPT|SOUND)\s*:\s*(.*)$", line, re.I)
        if m and cur is not None:
            cur[{"caption": "caption", "prompt": "prompt", "sound": "sfx"}[m.group(1).lower()]] = m.group(2)
    return d


def prompts_text(d):
    chars = " ".join(f"{c['name']}: {c['look']}." for c in d.get("characters", []))
    out = ["COPY-PASTE PROMPTS  (paste into your AI image/video tool; save each result as shot_01.mp4, shot_02.mp4 ...)",
           f"Style for all shots: {d.get('style','')}", f"Characters (keep identical): {chars}", "",
           "TIP: first make ONE clean image of each character, then use image-to-video for every shot so they look the "
           "same. Ask for vertical 9:16, 5-8 seconds, no text in the picture.", ""]
    for i, s in enumerate(d.get("shots", []), 1):
        out += [f"SHOT {i}  ->  save as shot_{i:02d}.mp4", f"  {d.get('style','')}. {chars} {s.get('prompt','')} "
                "Vertical 9:16, smooth cartoon animation, no text.", f"  sound idea: {s.get('sfx','')}", ""]
    return "\n".join(out)


def write_story(idea, shots=7, style="cute 3D cartoon, bright colors, soft light, funny and wholesome"):
    from core.llm import main_brain, strip_think
    shots = max(4, min(int(shots or 7), 12))
    sysmsg = (
        "You invent ORIGINAL short funny wordless cartoon-animal stories for YouTube Shorts (vertical, 30-50 seconds). "
        "Do not copy any existing character, brand or video. Make 2 simple original animal characters with a fixed look. "
        f"Write {shots} shots, each ONE simple action that an AI video tool can animate in about 5 seconds, with a clear "
        "beginning, a funny problem and a sweet payoff at the end. Reply with ONLY JSON: "
        "{\"title\":\"<=60 chars honest, may include 1 emoji\",\"description\":\"1-2 sentences\",\"tags\":[\"8 tags\"],"
        "\"characters\":[{\"name\":\"..\",\"look\":\"fixed visual description: species, colors, size, clothes, eyes\"}],"
        "\"shots\":[{\"caption\":\"<=6 words big on-screen text, or empty\","
        "\"prompt\":\"what happens, camera, setting, using the character names\",\"sfx\":\"sound idea\"}]}")
    r = main_brain().chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": f"Idea: {idea}"}])
    raw = strip_think(r.get("content", "") or "")
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise RuntimeError("The AI did not return a story. Try again.")
    d = json.loads(m.group(0))
    d["shots"] = [s for s in d.get("shots", []) if str(s.get("prompt", "")).strip()]
    if not d["shots"]:
        raise RuntimeError("The story came back empty. Try again.")
    d["idea"], d["style"], d["edited"] = idea, style, False
    name = V.slug(d.get("title") or idea) + "-short"
    save_story(name, d)
    return name, d


# ------------------------------------------------------------------ build
def _find_shot(folder, i):
    for ext in VEXT + IEXT:
        f = os.path.join(folder, f"shot_{i:02d}{ext}")
        if os.path.exists(f):
            return f
    return None


def _caption_png(text, out, size=96, SW=SW, SH=SH):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    if not text.strip():
        im.save(out)
        return out
    dr = ImageDraw.Draw(im)
    f = V._font(size)
    lines = V._wrap(dr, text.upper(), f, SW - 160)
    y = int(SH * 0.70)
    for ln in lines:
        tw = dr.textlength(ln, font=f)
        dr.text(((SW - tw) / 2, y), ln, font=f, fill=(255, 255, 255, 255), stroke_width=9, stroke_fill=(20, 20, 40, 255))
        y += int(size * 1.15)
    im.save(out)
    return out


def _title_card(text, n, out, SW=SW, SH=SH):
    from PIL import Image, ImageDraw
    im = V._gradient(SW, SH, (255, 214, 120), (255, 150, 120))
    dr = ImageDraw.Draw(im)
    f = V._font(70)
    lines = V._wrap(dr, f"Shot {n}", f, SW - 200)
    dr.text((SW / 2 - dr.textlength(lines[0], font=f) / 2, SH * 0.35), lines[0], font=f, fill=(90, 50, 40))
    f2 = V._font(46)
    y = SH * 0.45
    for ln in V._wrap(dr, "(placeholder - make this clip in your AI video tool)", f2, SW - 200):
        dr.text((SW / 2 - dr.textlength(ln, font=f2) / 2, y), ln, font=f2, fill=(120, 70, 60))
        y += 60
    im.save(out)
    return out


def build_short(project, seconds_per_still=3.0, max_seconds=None, aspect="9:16"):
    SW, SH = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    if max_seconds is None:
        max_seconds = 58 if aspect == "9:16" else 1800
    ff = V.ffmpeg_exe()
    d = load_story(project)
    folder = short_dir(project)
    tmp = os.path.join(folder, "tmp")
    os.makedirs(tmp, exist_ok=True)
    VFx = f"scale={SW}:{SH}:force_original_aspect_ratio=increase,crop={SW}:{SH},setsar=1,fps=30,format=yuv420p"
    clips, made, missing = [], 0, 0
    for i, s in enumerate(d["shots"], 1):
        V._say(f"Short: shot {i}/{len(d['shots'])}")
        src = _find_shot(folder, i)
        cap = _caption_png(s.get("caption", ""), os.path.join(tmp, f"cap_{i:02d}.png"), 96 if aspect == "9:16" else 80, SW, SH)
        out = os.path.join(tmp, f"clip_{i:02d}.mp4")
        if src is None:
            missing += 1
            src = _title_card(s.get("caption", ""), i, os.path.join(tmp, f"card_{i:02d}.png"), SW, SH)
        else:
            made += 1
        if src.lower().endswith(VEXT):
            inp = [ff, "-y", "-i", src, "-i", cap]
            tlim = []
        else:
            inp = [ff, "-y", "-loop", "1", "-t", f"{seconds_per_still}", "-i", src, "-i", cap]
            tlim = ["-t", f"{seconds_per_still}"]
        flt = (f"[0:v]{VFx}[v];[v][1:v]overlay=0:0,format=yuv420p[o]")
        V._run(inp + ["-filter_complex", flt, "-map", "[o]", "-an"] + V.vcodec() + [
                      "-r", "30"] + tlim + [out])
        clips.append(out)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for c in clips:
            f.write("file '" + c.replace("\\", "/").replace("'", "'\\''") + "'\n")
    joined = os.path.join(tmp, "joined.mp4")
    V._run([ff, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
    total = min(V.duration(joined), max_seconds)
    final = os.path.join(folder, "short_final.mp4" if aspect == "9:16" else "movie_final.mp4")
    music = next((os.path.join(folder, "music" + e) for e in (".mp3", ".wav", ".m4a")
                  if os.path.exists(os.path.join(folder, "music" + e))), None)
    fade = ["-vf", f"fade=t=in:d=0.3,fade=t=out:st={max(0, total - 0.5):.2f}:d=0.5"]
    enc = V.vcodec() + ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
           "-t", f"{total:.2f}", "-movflags", "+faststart"]
    if music:
        V._run([ff, "-y", "-i", joined, "-stream_loop", "-1", "-i", music, "-map", "0:v:0", "-map", "1:a:0"] + fade + enc +
               ["-af", f"volume=0.5,afade=t=out:st={max(0, total - 1):.2f}:d=1", final])
    else:
        V._run([ff, "-y", "-i", joined, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v:0", "-map", "1:a:0"] +
               fade + enc + [final])
    d["built"], d["made"], d["missing"], d["music"] = True, made, missing, bool(music)
    save_story(project, d)
    return final, made, missing, bool(music), total


def checklist(project):
    d = load_story(project)
    warn = []
    if d.get("missing"):
        warn.append(f"{d['missing']} shot(s) are still placeholder cards - make those clips in your AI video tool.")
    if not d.get("music"):
        warn.append("No music: add your royalty-free track as short/music.mp3 (YouTube Audio Library is free).")
    if not d.get("edited"):
        warn.append("You did not edit the story. Add your own twist so it is not like every other AI animal Short.")
    lines = ["BEFORE YOU UPLOAD (Shorts)"] + [f"  [WARN] {x}" for x in warn] + [
        "  [ ] This is AI-generated: answer YouTube's 'altered or synthetic content' question YES.",
        "  [ ] Original characters and story only - do not copy another channel's video or characters.",
        "  [ ] Channels full of near-identical mass-produced AI animal clips get demonetized. Keep a series with its own "
        "named characters, a real story and your own voice/ideas.",
        "  [ ] Shorts: under 3 minutes, 9:16 vertical. Wide 16:9 videos are normal YouTube videos.",
        "  [ ] Upload as PRIVATE first, watch it on your phone, then publish.",
        "  [ ] No guarantee of views or money. Shorts monetization needs the Partner Program thresholds."]
    return "\n".join(lines)


@tool("STORY SHORT step 1: write an original wordless cartoon-animal story (shots + copy-paste AI prompts) for a YouTube Short.",
      {"idea": ("string", "story idea, e.g. 'a clumsy monkey spills fruit and a white cat fixes it with a surprise'"),
       "shots": ("integer", "number of shots, default 7")})
def short_story(idea, shots=7):
    name, d = write_story(idea, shots)
    return f"Story saved as project '{name}'. Open 🐱 Story Short to edit, then make the clips.\n\n" + story_to_text(d)[:3000]


@tool("STORY SHORT step 2: join the shot clips (short/shot_01.mp4 ...) into one vertical 1080x1920 Short with captions + music.",
      {"project": ("string", "story project name")})
def short_build(project):
    final, made, missing, music, total = build_short(project)
    return f"Short ready: {final} ({total:.0f}s, {made} real clips, {missing} placeholders)\n\n" + checklist(project)
