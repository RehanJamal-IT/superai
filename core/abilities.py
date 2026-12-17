"""
AIBrain ABILITIES - one brain, three special skills.

   THINK   deep step-by-step reasoning (plans, maths, comparisons, decisions)   -> aibrain-think  (built from qwen3:14b, thinking ON)
   CODE    writing / fixing code and scripts                                      -> aibrain-code   (built from qwen3:30b-a3b)
   VISION  looking at photos, screenshots, charts, documents                      -> aibrain-vision (built from qwen3-vl:8b)

Everything else stays on the normal fast/main brain. SuperAI picks the ability by itself from what you write
(or attach); you can force one by starting your message with  think:  code:  or  see:
If a special model is not installed yet, SuperAI quietly uses the normal brain, nothing breaks.
Built by aibrain/make_abilities.py (Make_Abilities.bat). Honest note: these are open models re-packed with your own
instructions, not new weights trained from zero; fine-tuning on your own good examples comes later.
"""
import os
import re

import requests

from core.config import config

IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")

CODE_WORDS = ("code", "script", "python", "powershell", "bash", "batch file", ".bat", ".ps1", ".py", "javascript", "html",
              "css", "sql", "regex", "function", "class ", "bug", "error:", "traceback", "kotlin", "java ", "c#", "json",
              "api", "compile", "debug", "fix the program", "write a program", "automation script", "gpo script")
THINK_WORDS = ("think", "reason", "step by step", "analyze", "analyse", "analysis", "compare", "pros and cons", "plan ",
               "strategy", "why ", "decide", "which is better", "calculate", "prove", "puzzle", "explain how", "root cause",
               "troubleshoot", "design ", "architecture", "evaluate", "risk")
SEE_WORDS = ("screenshot", "this image", "this photo", "this picture", "look at", "what is in", "what's in", "read this image",
             "chart", "see this", "on my screen")


def _installed():
    try:
        r = requests.get(config["ollama_url"].rstrip("/") + "/api/tags", timeout=3)
        return {m["name"] for m in r.json().get("models", [])}
    except Exception:
        return set()


def _have(name, have):
    return bool(name) and (name in have or name + ":latest" in have)


def model_for(role):
    """Model name for an ability, or None if it is off / not installed yet."""
    if not config.get("abilities_on", True):
        return None
    name = {"think": config.get("brain_think"), "code": config.get("brain_code"),
            "vision": config.get("brain_vision")}.get(role)
    return name if _have(name, _installed()) else None


def detect(text, attachments=None):
    """'vision' | 'code' | 'think' | None.  Prefix  think: / code: / see:  forces one."""
    t = (text or "").strip().lower()
    for pre, role in (("think:", "think"), ("code:", "code"), ("see:", "vision")):
        if t.startswith(pre):
            return role
    if any(str(a).lower().endswith(IMG_EXT) for a in (attachments or [])) or \
            re.search(r"[\w:\\/.\- ]+\.(png|jpe?g|webp|bmp)\b", t) and any(w in t for w in SEE_WORDS + ("image", "photo", "picture")):
        return "vision"
    code = sum(w in t for w in CODE_WORDS)
    if any(v in t for v in ("make ", "build ", "create ", "develop ", "program ")) and \
            any(n in t for n in ("system", "app", "program", "tool", "software", "website", "bot", "game", "standalone", "installer")):
        code += 2
    think = sum(w in t for w in THINK_WORDS)
    if code >= 2 or (code >= 1 and ("write" in t or "fix" in t or "create" in t)):
        return "code"
    if think >= 1 and len(t) > 40:
        return "think"
    return None


def see(image_paths, question="Describe this image in detail. Read all visible text exactly."):
    """Ask the vision brain about one or more images. Returns text (or a short reason why not)."""
    import base64
    from core.llm import OllamaProvider, LLMError
    m = model_for("vision") or (config.get("local_vision_model") if _have(config.get("local_vision_model"), _installed()) else None)
    if not m:
        return "(No vision model installed - run Make_Abilities.bat or `ollama pull qwen3-vl:8b`.)"
    imgs = []
    for p in image_paths:
        p = str(p)
        if p.lower().endswith(IMG_EXT) and os.path.exists(p):
            with open(p, "rb") as f:
                imgs.append(base64.b64encode(f.read()).decode())
    if not imgs:
        return "(No readable image file found.)"
    try:
        r = OllamaProvider(m, think=False).chat([{"role": "user", "content": question, "images": imgs[:4]}], temperature=0.2)
        return r["content"] or "(the vision brain returned nothing)"
    except LLMError as e:
        return f"(vision brain failed: {e})"
