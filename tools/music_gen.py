"""
MAKE MUSIC FROM TEXT ("5 minutes of feel-good instrumental music with flute and handpan, as mp3").

Engine: ACE-Step 1.5 (open model, MIT licence per its README, runs on your own RTX card, no cost, offline after the first download).
It is installed ONCE by Install_MusicAI.bat into  D:\\SuperAI\\ext\\ACE-Step-1.5  (its own Python, it does not touch SuperAI's).
This tool starts its local server, orders the song, saves the mp3 in  D:\\SuperAI\\data\\music\\  and stops the server again
so your GPU memory is free for the AI brain.
Honest notes: AI music can wander or repeat; listen before you use it. If you publish it, say it is AI-generated.
Real flute/handpan sounds are imitated by the model, they are not recordings.
"""
import json
import os
import re
import subprocess
import time
import urllib.parse

import requests

from tools.registry import tool


def _say(text):
    """Show a progress line in the SuperAI window."""
    try:
        from core.runtime import runtime
        runtime.emit("progress", text)
    except Exception:
        pass


def _bar(pct, label, started):
    pct = max(0, min(100, int(pct)))
    done = pct // 5
    el = int(time.time() - started)
    _say(f"🎵 {label}  [{'█' * done}{'░' * (20 - done)}] {pct}%  ({el // 60}:{el % 60:02d} elapsed)")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = os.path.join(ROOT, "ext", "ACE-Step-1.5")
OUT = os.path.join(ROOT, "data", "music")
API = "http://127.0.0.1:8001"


def installed():
    return os.path.exists(os.path.join(EXT, "pyproject.toml"))


def _up():
    try:
        requests.get(API + "/health", timeout=2)
        return True
    except requests.RequestException as e:
        return isinstance(e, requests.exceptions.HTTPError)
    except Exception:
        return False


def _alive():
    try:
        requests.get(API, timeout=2)
        return True
    except Exception:
        return False


def _uv():
    for p in (os.path.join(os.path.expanduser("~"), ".local", "bin", "uv.exe"), "uv"):
        if p == "uv" or os.path.exists(p):
            return p
    return "uv"


def _start(started=None):
    started = started or time.time()
    from tools import image_gen
    image_gen._free_vram()                                   # let Ollama give the GPU back first
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    log = open(os.path.join(ROOT, "logs", "music_gen.log"), "a", encoding="utf-8")
    proc = subprocess.Popen([_uv(), "run", "acestep-api"], cwd=EXT, stdout=log, stderr=log, creationflags=flags)
    t0 = time.time()
    while time.time() - t0 < 900:                             # first start downloads the model: can take a while
        if proc.poll() is not None:
            raise RuntimeError("The music engine stopped at start-up. See D:\\SuperAI\\logs\\music_gen.log")
        if _alive():
            return proc
        _bar(min(15, (time.time() - t0) / 6), "Starting music engine (first time can take long)", started)
        time.sleep(3)
    proc.terminate()
    raise RuntimeError("The music engine did not start in 15 minutes (first start downloads the model).")


def _stop(proc):
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass


def _order(prompt, seconds, bpm):
    body = {"prompt": prompt, "lyrics": "[Instrumental]", "audio_duration": seconds, "audio_format": "mp3",
            "batch_size": 1, "thinking": False, "use_random_seed": True}
    if bpm:
        body["bpm"] = int(bpm)
    r = requests.post(API + "/release_task", json=body, timeout=60)
    r.raise_for_status()
    tid = (r.json().get("data") or {}).get("task_id")
    if not tid:
        raise RuntimeError("The music engine did not accept the job: " + r.text[:300])
    return tid


def _wait(tid, limit=1800, secs=180, started=None):
    t0 = time.time()
    started = started or t0
    est = max(60, secs * 0.6)                      # rough guess; the bar is an estimate, not exact
    while time.time() - t0 < limit:
        r = requests.post(API + "/query_result", json={"task_id_list": [tid]}, timeout=60).json()
        item = (r.get("data") or [{}])[0]
        st = item.get("status")
        if st == 1:
            res = json.loads(item["result"]) if isinstance(item.get("result"), str) else item.get("result")
            res = res[0] if isinstance(res, list) else res
            return res["file"]
        if st == 2:
            raise RuntimeError("The music engine failed on this job: " + str(item.get("result"))[:300])
        real = None
        for k in ("progress", "percent"):
            try:
                v = float(item.get(k))
                real = v * 100 if v <= 1 else v
                break
            except Exception:
                pass
        guess = 15 + 80 * min(1.0, (time.time() - t0) / est)
        _bar(min(95, real if real is not None else min(guess, 93)), "Composing your music", started)
        time.sleep(4)
    raise RuntimeError("Timed out waiting for the song.")


STYLES = {   # style name -> description the music model understands
    "piano": "emotional solo piano, soft felt piano, gentle reverb",
    "guitar": "warm acoustic guitar fingerpicking, soft light percussion",
    "strings": "lush cinematic string orchestra, violins and cellos, emotional swells",
    "cinematic": "epic cinematic orchestral score, strings, brass, deep drums, rising tension",
    "arabic": "Arabic instrumental, oud, qanun, ney flute, darbuka, warm and rhythmic",
    "oud": "solo oud, Middle Eastern, expressive, soft frame drum",
    "sitar": "Indian classical instrumental, sitar, tabla, tanpura drone, calm raga feel",
    "santoor": "Indian santoor and bansuri flute, serene, tabla light rhythm",
    "lofi": "lo-fi hip hop beat, dusty drums, mellow electric piano, vinyl crackle, chill",
    "jazz": "smooth jazz, upright bass, brushed drums, soft saxophone, piano, late night",
    "ambient": "ambient atmospheric pads, slow evolving synthesizers, deep calm, spacious",
    "electronic": "uplifting electronic, synth arpeggios, steady beat, bright pads",
    "orchestral": "full orchestra, hopeful melody, strings, woodwinds, French horn, harp",
    "acoustic": "feel-good acoustic pop instrumental, guitar, light drums, claps, ukulele",
    "meditation": "meditation music, singing bowls, soft pads, slow, peaceful",
    "nature": "peaceful nature music, piano and strings, harp, birdsong feel",
    "handpan": "handpan and bamboo flute, calm, warm, meditative",
    "rock": "instrumental rock, electric guitar lead, bass, driving drums",
    "epic": "epic trailer music, huge drums, choir-like pads, brass, powerful",
    "kids": "playful happy kids music, xylophone, ukulele, whistling, bouncy",
}


@tool("Create a NEW piece of MUSIC from a text description and save it as an mp3 (text-to-music, instrumental): "
      "'make music / a song / a track / background music ...'. Use this for music and audio, NEVER make_image. "
      "FOLLOW THE USER'S WORDS for instruments and mood. Only if the user names no instrument, pick a DIFFERENT style each time "
      "(piano, guitar, strings, cinematic, arabic oud, lofi, jazz, ambient, orchestral, acoustic, electronic ...) - do NOT default to flute or handpan. "
      "Takes a few minutes for a long track.",
      {"prompt": ("string", "mood + instruments + tempo in English, e.g. 'uplifting acoustic guitar and piano, light percussion, hopeful, 90 bpm' or 'calm lofi beat with mellow keys'"),
       "style": ("string", "optional preset: " + " | ".join(STYLES)),
       "minutes": ("number", "length in minutes, 0.5 to 10 (default 3)"),
       "bpm": ("integer", "tempo, optional (60-120 is calm)")})
def make_music(prompt, minutes=3, bpm=0, style=""):
    prompt = (prompt or "").strip()
    if not prompt:
        return "Tell me what kind of music you want."
    if not installed():
        return ("The music engine is not installed yet. Tell Rehan: run  D:\\SuperAI\\Install_MusicAI.bat  once "
                "(downloads about 15 GB in total, free), then ask again.")
    secs = int(max(10, min(600, float(minutes or 3) * 60)))
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    st = (style or "").strip().lower()
    if st in STYLES:
        prompt = prompt + ", " + STYLES[st]
    elif not any(k in prompt.lower() for k in ("piano", "guitar", "violin", "string", "oud", "sitar", "synth", "drum", "flute", "harp",
                                               "sax", "orchestra", "bell", "kalimba", "bowl", "lofi", "lo-fi", "ukulele", "cello", "beat")):
        import random                                    # the user named no instrument: vary it, do not always give the same sound
        st = random.choice(["piano", "guitar", "strings", "acoustic", "lofi", "ambient", "orchestral", "arabic", "jazz", "electronic"])
        prompt = prompt + ", " + STYLES[st]
    full = prompt if "instrumental" in prompt.lower() else prompt + ", instrumental"
    full += ", no vocals, no singing, clean studio quality"
    name = re.sub(r"[^a-z0-9]+", "_", prompt.lower())[:40].strip("_") or "music"
    out = os.path.join(OUT, f"{name}_{int(time.time())}.mp3")
    proc = None
    t_all = time.time()
    try:
        _bar(1, "Preparing", t_all)
        if not _alive():
            proc = _start(t_all)
        _bar(15, "Engine ready, ordering the song", t_all)
        tid = _order(full, secs, bpm)
        f = _wait(tid, secs=secs, started=t_all)
        _bar(97, "Saving the mp3", t_all)
        url = f if f.startswith("http") else API + (f if f.startswith("/") else "/v1/audio?path=" + urllib.parse.quote(f, safe=""))
        with requests.get(url, timeout=300, stream=True) as r:
            r.raise_for_status()
            with open(out, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
    except Exception as e:
        return ("I could NOT make the music. Tell Rehan this exact error (do not guess another cause): "
                f"{type(e).__name__}: {str(e)[:300]}  (details: D:\\SuperAI\\logs\\music_gen.log)")
    finally:
        if proc is not None:
            _stop(proc)
    _bar(100, "Done", t_all)
    try:
        os.startfile(out)
    except Exception:
        pass
    return (f"Music saved: {out}  (about {secs // 60} min {secs % 60} s, mp3). It is AI-generated: listen to it first, "
            "and say it is AI-made if you publish it.")
