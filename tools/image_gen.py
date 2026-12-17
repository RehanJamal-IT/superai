"""
MAKE A PICTURE FROM TEXT ("draw me the Burj Khalifa at sunset").  This is text-to-image - a different job from Quick Edit
(which only changes photos you already have).

Two engines, SuperAI picks the first one that is ready:
  1. LOCAL  - runs on your RTX card, free and offline.  Needs Install_ImageAI.bat once (installs the picture engine and downloads
              Stable Diffusion XL, about 7 GB).  Never downloads anything by itself.
  2. FAL.AI - online, about 0.3 US cents per picture, uses the same fal.ai key as the AI-movie engine (your key, your account).
If neither is ready the tool tells you exactly what to do. Pictures are saved in  D:\\SuperAI\\data\\images\\
Honest note: AI pictures can look wrong (hands, text, buildings with odd details); check the result. Say if a picture is AI-made when you publish it.
"""
import os
import re
import time

from tools.registry import tool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "images")
MODEL_DIR = os.path.join(ROOT, "data", "imgmodels", "sdxl")
SIZES = {"square": (1024, 1024, "square_hd"), "wide": (1344, 768, "landscape_16_9"), "tall": (768, 1344, "portrait_16_9")}
_pipe = {}

NEG = ("blurry, deformed, warped, distorted, low quality, watermark, text, logo, cropped, duplicate buildings, twin towers, "
       "two towers, extra towers, floating objects, bad perspective, oversaturated, cartoon")
# facts the picture model does not reliably know: add them for famous places so the shape comes out right
HINTS = {
    "burj khalifa": ("ONE single tall slender skyscraper, the Burj Khalifa in Dubai: a three-lobed (Y-shaped) tower that narrows "
                     "in spiralling steps (setbacks) up to one thin needle spire, silvery-blue reflective glass and steel, "
                     "only one tower in the picture, realistic proportions, professional architecture photography"),
    "burj al arab": ("the Burj Al Arab hotel in Dubai: one sail-shaped white tower on its own artificial island, "
                     "translucent white sail fabric facade, realistic, professional photography"),
    "dubai frame": "the Dubai Frame: one huge rectangular golden picture-frame shaped building, realistic photography",
}


def _enrich(prompt):
    low = prompt.lower()
    extra = " ".join(v for k, v in HINTS.items() if k in low)
    base = prompt.strip().rstrip(".")
    return (base + ". " + extra + ". Highly detailed, sharp focus, natural light, 8k, photorealistic.").strip() if extra else \
        base + ". Highly detailed, sharp focus, natural light, photorealistic."


def local_ready():
    return os.path.exists(os.path.join(MODEL_DIR, "model_index.json"))


def _free_vram():
    """Ask Ollama to unload its models first (the brain alone uses ~10 GB of the 16 GB card)."""
    try:
        import requests
        from core.config import config
        url = config["ollama_url"].rstrip("/")
        for m in requests.get(url + "/api/ps", timeout=5).json().get("models", []):
            requests.post(url + "/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=30)
        time.sleep(2)
    except Exception:
        pass


def _log(msg):
    try:
        import traceback
        os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
        with open(os.path.join(ROOT, "logs", "image_gen.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n" + traceback.format_exc() + "\n")
    except Exception:
        pass


def _local_batch(prompt, w, h, outs, seeds):
    """Load the picture model, make all pictures, then FREE the GPU again so the AI brain can come back."""
    import gc
    import torch
    from diffusers import AutoPipelineForText2Image
    _free_vram()
    pipe = AutoPipelineForText2Image.from_pretrained(MODEL_DIR, torch_dtype=torch.float16, variant="fp16", local_files_only=True)
    pipe.enable_model_cpu_offload()                      # keeps GPU memory use low
    try:
        for out, seed in zip(outs, seeds):
            gen = torch.Generator("cpu").manual_seed(int(seed))
            img = pipe(prompt=prompt, negative_prompt=NEG, width=w, height=h, num_inference_steps=40,
                       guidance_scale=7.0, generator=gen).images[0]
            img.save(out)
    finally:
        del pipe
        gc.collect()
        torch.cuda.empty_cache()
    return outs


def _fal(prompt, fal_size, out, best=False):
    from tools import video_ai as A
    model = "fal-ai/flux/dev" if best else A.IMAGE_MODEL            # flux/dev = clearly better detail, costs more (check fal.ai/pricing)
    payload = {"prompt": prompt, "image_size": fal_size, "num_images": 1}
    if best:
        payload.update({"num_inference_steps": 28, "guidance_scale": 3.5})
    res = A.run_model(model, payload, wait_s=300, poll=2)
    u = A._first_url(res, (".png", ".jpg", ".jpeg", ".webp"))
    if not u:
        raise RuntimeError("fal.ai sent no picture back.")
    ext = os.path.splitext(u.split("?")[0])[1] or ".png"
    return A._download(u, os.path.splitext(out)[0] + ext)


@tool("Create a NEW picture from a text description (text-to-image): 'make / draw / generate a picture or image of ...'. PICTURES ONLY - never for music, audio or video. "
      "NOT for changing a photo that already exists (use quick_edit for that). Describe subject, place, light and style in English for the best result. "
      "For the best result use count=4 (four versions to choose from). Use quality=best ONLY if the user asks for it (needs an online key).",
      {"prompt": ("string", "what the picture should show, in detail (English works best)"),
       "size": ("string", "square | wide | tall (default square)"),
       "count": ("integer", "how many versions to make, 1-4 (default 1; local engine only)"),
       "quality": ("string", "normal (default) | best  (best = online FLUX model, costs money, needs a fal.ai key; leave normal otherwise)"),
       "engine": ("string", "auto | local | cloud (default auto)")})
def make_image(prompt, size="square", count=1, quality="normal", engine="auto"):
    prompt = (prompt or "").strip()
    if not prompt:
        return "Tell me what the picture should show."
    full = _enrich(prompt)
    w, h, fal_size = SIZES.get((size or "square").lower(), SIZES["square"])
    os.makedirs(OUT, exist_ok=True)
    name = re.sub(r"[^a-z0-9]+", "_", prompt.lower())[:40].strip("_") or "picture"
    stamp = int(time.time())
    best = str(quality).lower() == "best"
    try:                                               # the online engine is only an option when a fal.ai key exists
        from tools import video_ai as _A
        has_key = bool(_A.get_key())
    except Exception:
        has_key = False
    if not has_key:
        best = False
        engine = "local" if local_ready() else engine
    n = max(1, min(4, int(count or 1)))
    errors, paths, used = [], [], ""
    if engine in ("auto", "local") and local_ready() and not best:
        try:
            outs = [os.path.join(OUT, f"{name}_{stamp}_v{k + 1}.png") for k in range(n)]
            paths = _local_batch(full, w, h, outs, [stamp + k * 7919 for k in range(n)])
            used = "local (your RTX card, free)"
        except Exception as e:
            _log("local engine failed")
            errors.append(f"local engine error: {type(e).__name__}: {str(e)[:300]}")
    if not paths and engine in ("auto", "cloud"):
        try:
            from tools import video_ai as A
            if A.get_key():
                paths.append(_fal(full, fal_size, os.path.join(OUT, f"{name}_{stamp}.png"), best=best))
                used = "fal.ai online, FLUX " + ("dev (best, about 2-4 US cents)" if best else "schnell (about $0.003)")
            else:
                errors.append("cloud: no fal.ai key saved")
        except Exception as e:
            errors.append(f"cloud: {str(e)[:160]}")
    if not paths:
        return ("I could NOT make the picture. Tell Rehan this exact error (do not guess a different cause):\n"
                + ("\n".join(errors) + "\n(details: D:\\SuperAI\\logs\\image_gen.log)\n" if errors else "No engine is ready.\n")
                + "Fix (once): run  D:\\SuperAI\\Install_ImageAI.bat  (free local engine, about 7 GB download), "
                  "or save your fal.ai key in the Story Short window (online, a fraction of a cent per picture).")
    for p in paths:
        try:
            os.startfile(p)
        except Exception:
            pass
    return ("Picture(s) saved:\n" + "\n".join(paths) + f"\nMade with: {used}. AI-generated - check the details, "
            "and say it is AI-made if you publish it. If the shape is wrong, ask again with count=4 or quality=best.")
