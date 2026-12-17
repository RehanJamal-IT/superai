"""
AI MOVIE ENGINE - lets SuperAI order real AI-generated video clips for every shot of a story, then join them.

The heavy AI video models (Kling, Veo, Sora, Hailuo, LTX ...) cannot run on a normal laptop, so SuperAI calls them online
through fal.ai (one account + one API key, pay per clip). YOU add the key and YOU confirm the cost before anything is bought.

Flow per shot:   prompt -> picture (image model) -> animated clip (image-to-video model) -> short/shot_XX.mp4
Then build_short() joins the clips (vertical 9:16 or wide 16:9) with captions + your music.

Your key is read from  <SuperAI data>/fal_key.txt  or the FAL_KEY environment variable. It is never printed or logged.
Prices below are the numbers fal.ai listed when this was written - they change. Check https://fal.ai/models.
"""
import base64
import json
import mimetypes
import os
import re
import time
import urllib.error
import urllib.request

from tools.registry import tool
from tools import video_studio as V
from tools import video_shorts as S

QUEUE = "https://queue.fal.run"
IMAGE_MODEL = "fal-ai/flux/schnell"
IMAGE_PRICE = 0.003          # rough USD per picture (check fal.ai)

# label -> (endpoint id, approx USD per second of video, note)
VIDEO_MODELS = {
    "Fast & cheap  (Kling 2.5 Turbo)":   ("fal-ai/kling-video/v2.5-turbo/pro/image-to-video", 0.07, "good all-round"),
    "Better quality (Kling 3.0 Pro)":    ("fal-ai/kling-video/v3/pro/image-to-video", 0.112, "best motion, 3-15s"),
    "Google Veo 3.1 Fast":               ("fal-ai/veo3.1/fast/image-to-video", 0.10, "with sound costs more"),
    "Google Veo 3.1 (cinema)":           ("fal-ai/veo3.1/image-to-video", 0.20, "highest quality, 4-8s"),
    "Hailuo 2.3 Standard":               ("fal-ai/minimax/hailuo-2.3/standard/image-to-video", 0.05, "price not confirmed"),
}
DEFAULT_MODEL = "Fast & cheap  (Kling 2.5 Turbo)"


class AIError(RuntimeError):
    pass


# ------------------------------------------------------------------ key + http
def key_path():
    return os.path.join(os.path.dirname(V.root_dir()), "fal_key.txt")


def get_key():
    k = os.environ.get("FAL_KEY", "").strip()
    if not k and os.path.exists(key_path()):
        with open(key_path(), encoding="utf-8") as f:
            k = f.read().strip()
    return k


def save_key(k):
    with open(key_path(), "w", encoding="utf-8") as f:
        f.write(k.strip())


def _req(method, url, body=None, key=None, timeout=120):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Key {key or get_key()}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode("utf-8", "replace")[:400]
        except Exception:
            msg = ""
        raise AIError(f"HTTP {e.code} {msg}".replace(get_key() or "§", "***"))
    except urllib.error.URLError as e:
        raise AIError(f"No internet / server unreachable: {e.reason}")


def run_model(endpoint, payload, wait_s=900, poll=4):
    """Submit to the fal queue, wait, return the result JSON."""
    job = _req("POST", f"{QUEUE}/{endpoint}", payload)
    rid = job.get("request_id")
    if not rid:
        raise AIError("fal.ai did not accept the job.")
    status_url = job.get("status_url") or f"{QUEUE}/{endpoint}/requests/{rid}/status"
    result_url = job.get("response_url") or f"{QUEUE}/{endpoint}/requests/{rid}"
    t0 = time.time()
    while True:
        st = _req("GET", status_url)
        if st.get("error"):
            raise AIError(str(st["error"])[:300])
        if st.get("status") == "COMPLETED":
            break
        if time.time() - t0 > wait_s:
            raise AIError("Timed out waiting for the clip.")
        time.sleep(poll)
    return _req("GET", result_url)


def _first_url(obj, exts):
    if isinstance(obj, dict):
        for k in ("url",):
            u = obj.get(k)
            if isinstance(u, str) and u.lower().split("?")[0].endswith(exts):
                return u
        for v in obj.values():
            r = _first_url(v, exts)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _first_url(v, exts)
            if r:
                return r
    return None


def _download(url, out):
    with urllib.request.urlopen(url, timeout=300) as resp, open(out, "wb") as f:
        f.write(resp.read())
    return out


def _data_uri(path):
    mt = mimetypes.guess_type(path)[0] or "image/png"
    with open(path, "rb") as f:
        return f"data:{mt};base64," + base64.b64encode(f.read()).decode()


# ------------------------------------------------------------------ steps
def make_picture(prompt, out, aspect="9:16"):
    size = "portrait_16_9" if aspect == "9:16" else "landscape_16_9"
    try:
        res = run_model(IMAGE_MODEL, {"prompt": prompt, "image_size": size, "num_images": 1}, wait_s=300, poll=2)
    except AIError as e:
        if "422" not in str(e):
            raise
        res = run_model(IMAGE_MODEL, {"prompt": prompt}, wait_s=300, poll=2)
    u = _first_url(res, (".png", ".jpg", ".jpeg", ".webp"))
    if not u:
        raise AIError("No picture came back.")
    ext = os.path.splitext(u.split("?")[0])[1] or ".png"
    return _download(u, os.path.splitext(out)[0] + ext)


def animate(endpoint, image_path, prompt, out, aspect="9:16", seconds=5):
    base = {"image_url": _data_uri(image_path), "prompt": prompt}
    tries = [dict(base, aspect_ratio=aspect, duration=str(seconds)), dict(base, duration=str(seconds)), base]
    last = None
    for payload in tries:                    # models differ in accepted fields: fall back to the bare minimum
        try:
            res = run_model(endpoint, payload)
            u = _first_url(res, (".mp4", ".mov", ".webm"))
            if not u:
                raise AIError("No video came back.")
            return _download(u, out)
        except AIError as e:
            last = e
            if "422" not in str(e):
                raise
    raise last


def estimate(project, model_label=DEFAULT_MODEL, seconds=5):
    d = S.load_story(project)
    n = len(d["shots"])
    price = VIDEO_MODELS[model_label][1]
    usd = n * (seconds * price + IMAGE_PRICE)
    return n, usd


def generate_clips(project, model_label=DEFAULT_MODEL, aspect="9:16", seconds=5, only_missing=True, stop=None):
    """Order picture + clip for every shot. Returns (made, skipped, failed list). Costs real money - the UI asks first."""
    if not get_key():
        raise AIError("No fal.ai key yet. Paste it in the Story Short window (🔑) - it stays on your laptop.")
    endpoint = VIDEO_MODELS[model_label][0]
    d = S.load_story(project)
    folder = S.short_dir(project)
    chars = " ".join(f"{c['name']}: {c['look']}." for c in d.get("characters", []))
    made, skipped, failed = 0, 0, []
    for i, s in enumerate(d["shots"], 1):
        if stop and stop():
            break
        if only_missing and S._find_shot(folder, i) and S._find_shot(folder, i).lower().endswith(S.VEXT):
            skipped += 1
            continue
        try:
            V._say(f"AI movie: shot {i}/{len(d['shots'])} - drawing picture")
            img = make_picture(f"{d.get('style','')}. {chars} {s['prompt']} No text, no watermark.",
                               os.path.join(folder, f"pic_{i:02d}.png"), aspect)
            V._say(f"AI movie: shot {i}/{len(d['shots'])} - animating (1-3 min)")
            animate(endpoint, img, f"{s['prompt']} Smooth natural cartoon motion, stable characters.",
                    os.path.join(folder, f"shot_{i:02d}.mp4"), aspect, seconds)
            made += 1
        except Exception as e:
            failed.append((i, str(e)[:200]))
    d["ai_model"] = model_label
    S.save_story(project, d)
    return made, skipped, failed


@tool("AI MOVIE ENGINE: order AI-generated video clips (via fal.ai, costs money) for every shot of a story project, then use short_build to join them. Needs the user's fal.ai key and his OK on the cost.",
      {"project": ("string", "story project name"),
       "confirmed": ("boolean", "true only after the user agreed to the cost")})
def movie_generate(project, confirmed=False):
    n, usd = estimate(project)
    if not confirmed:
        return (f"This would order {n} AI clips, about ${usd:.2f} (fal.ai prices change). Ask the user to confirm, "
                "or let him press 'Generate AI clips' in 🐱 Story Short.")
    made, skipped, failed = generate_clips(project)
    return f"AI clips made: {made}, skipped: {skipped}, failed: {failed}"
