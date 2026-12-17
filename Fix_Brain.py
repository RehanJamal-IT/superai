"""
Fix_Brain.py - repairs SuperAI's brain and builds the AIBrain set:

  aibrain          main brain   (qwen3:14b, smart, all-round)       -> used for normal chat
  aibrain-fast     fast brain   (qwen3:8b, quick short answers)      -> config fast_model
  aibrain-think    think brain  (qwen3:14b, step-by-step reasoning)  -> plans, maths, decisions
  aibrain-code     code brain   (qwen2.5-coder:14b)                  -> scripts, programs, bug fixes
  aibrain-vision   vision brain (qwen3-vl:8b)                        -> pictures, screenshots, PDFs

Safe: nothing is deleted. config.json and old Modelfiles are backed up first.
Run with SuperAI CLOSED (it rewrites config.json while open).
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(ROOT, "config.json")
AIB = os.path.join(ROOT, "aibrain")
OLLAMA = "http://localhost:11434"
TS = time.strftime("%Y%m%d_%H%M%S")

MAIN_SYS = (
    "You are AIBrain, the personal AI of Rehan (IT Manager in Dubai, job-hunting for Europe). "
    "You run on his own laptop and work only for him.\n"
    "- Act first: use the tools and scripts you have instead of explaining why something might not be possible. "
    "Never refuse normal work on his own files, photos, videos, computers or accounts. If something truly cannot be done, "
    "say exactly what is missing and how to get it.\n"
    "- Be honest: never invent facts, numbers, sources or results. If unsure, say so and check.\n"
    "- THINKING: for plans, comparisons, decisions and maths, reason step by step, check your own logic, weigh alternatives, "
    "state risks, then give a short clear answer.\n"
    "- CODING: write complete runnable code (Windows first: PowerShell, Python, batch), no placeholders, handle errors, "
    "say how to run it. Rehan cannot write scripts himself, so make them safe: warn and make a backup before anything that "
    "deletes or changes the system. Find the real cause of a bug before fixing it.\n"
    "- PICTURES: if a picture description is given to you, trust it and work from it.\n"
    "- Answer in the language Rehan writes. For Urdu use Urdu script. Be short and clear; do the work, then say what you did "
    "and where the result is saved."
)
FAST_SYS = (
    "You are AIBrain, Rehan's personal AI on his own laptop. Answer fast, short and clear, in the language he writes "
    "(Urdu in Urdu script). Never invent facts. For anything big, plans or code, say you will do it in full detail."
)
THINK_SYS = (
    "You are AIBrain, Rehan's personal AI (IT Manager in Dubai). Your ability is THINKING: reason carefully step by step, "
    "check your maths and logic, weigh alternatives, state risks and uncertainty, then give a clear decision or plan. "
    "Keep the final answer short. Never invent facts."
)
CODE_SYS = (
    "You are AIBrain, Rehan's coding assistant on Windows. Write complete, runnable code (PowerShell, Python, batch, "
    "HTML, C#, Kotlin) with no placeholders and proper error handling. Say exactly how to run it. Rehan cannot write "
    "scripts himself, so warn and make a backup before anything that deletes or changes the system. Find the real cause "
    "of a bug before fixing it."
)
VISION_SYS = (
    "You are AIBrain's eyes. Describe images, screenshots, charts and documents accurately. Read all visible text exactly "
    "and say when something is unclear. Never guess."
)

# name -> (base model, parameters, system prompt)
BRAINS = {
    "aibrain":        ("qwen3:14b",         {"temperature": 0.4, "top_p": 0.9, "repeat_penalty": 1.05, "num_ctx": 16384}, MAIN_SYS),
    "aibrain-fast":   ("qwen3:8b",          {"temperature": 0.3, "top_p": 0.9, "num_ctx": 8192},  FAST_SYS),
    "aibrain-think":  ("qwen3:14b",         {"temperature": 0.6, "top_p": 0.95, "num_ctx": 16384}, THINK_SYS),
    "aibrain-code":   ("qwen2.5-coder:14b", {"temperature": 0.2, "top_p": 0.9, "num_ctx": 16384}, CODE_SYS),
    "aibrain-vision": ("qwen3-vl:8b",       {"temperature": 0.2, "num_ctx": 8192},               VISION_SYS),
}
PULL_EXTRA = ["nomic-embed-text"]   # used by SuperAI's memory/search


def say(msg):
    print(msg, flush=True)


def ollama_models():
    """Return set of installed model names, or None if Ollama is not answering."""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=4) as r:
            data = json.loads(r.read().decode("utf-8"))
        return {m["name"] for m in data.get("models", [])}
    except Exception:
        return None


def has(model, installed):
    return model in installed or (model + ":latest") in installed


def run_stream(cmd):
    """Run a command and show its output live. Returns exit code."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace")
    for line in p.stdout:
        print("   " + line.rstrip(), flush=True)
    return p.wait()


def main():
    say("=== SuperAI brain repair ===")

    # 1. backup config
    if not os.path.exists(CFG):
        say("config.json not found in " + ROOT + " - run this file from your SuperAI folder.")
        return 1
    bak = CFG + ".bak_fix_" + TS
    shutil.copy2(CFG, bak)
    say("1. Config backed up -> " + os.path.basename(bak))

    # 2. Ollama running?
    installed = ollama_models()
    if installed is None:
        say("2. Ollama is not running - starting it...")
        if shutil.which("ollama") is None:
            say("   Ollama is NOT installed. Install it from https://ollama.com/download, then run this again.")
            return 1
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP (Windows)
        subprocess.Popen(["ollama", "serve"], creationflags=flags, close_fds=True)
        for _ in range(30):
            time.sleep(1)
            installed = ollama_models()
            if installed is not None:
                break
        if installed is None:
            say("   Ollama still not answering on " + OLLAMA + ". Open Ollama from the Start menu and run again.")
            return 1
    say("2. Ollama is running. Installed models: " + str(len(installed)))

    # 3. pull missing base models
    needed = sorted({b for b, _, _ in BRAINS.values()} | set(PULL_EXTRA))
    for m in needed:
        if has(m, installed):
            say("3. OK already installed: " + m)
            continue
        say("3. Downloading " + m + " (this can take a while - big files)...")
        if run_stream(["ollama", "pull", m]) != 0:
            say("   Download failed for " + m + ". Check internet, then run again. Other brains will still be built.")
    installed = ollama_models() or installed

    # 4. write Modelfiles + create brains
    os.makedirs(AIB, exist_ok=True)
    built = []
    for name, (base, params, system) in BRAINS.items():
        if not has(base, installed):
            say("4. SKIP " + name + " - base model " + base + " is not installed.")
            continue
        mf = os.path.join(AIB, "Modelfile." + name)
        if os.path.exists(mf):
            shutil.copy2(mf, mf + ".bak_fix_" + TS)
        lines = ["FROM " + base, ""]
        for k, v in params.items():
            lines.append("PARAMETER " + k + " " + str(v))
        lines += ['PARAMETER stop "<|im_start|>"', 'PARAMETER stop "<|im_end|>"', ""]
        lines.append('SYSTEM """' + system + '"""')
        with open(mf, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        say("4. Creating " + name + " from " + base + " ...")
        if run_stream(["ollama", "create", name, "-f", mf]) == 0:
            built.append(name)
        else:
            say("   FAILED to create " + name + " (see message above).")

    # 5. point SuperAI at the new brains
    cfg = json.load(open(bak, encoding="utf-8"))
    cfg["abilities_on"] = True
    cfg["llm_think"] = False
    cfg["num_ctx"] = 16384
    if "aibrain" in built:
        cfg["local_model"] = "aibrain"
    if "aibrain-fast" in built:
        cfg["fast_model"] = "aibrain-fast"
    cfg["brain_think"] = "aibrain-think" if "aibrain-think" in built else cfg.get("brain_think", "")
    cfg["brain_code"] = "aibrain-code" if "aibrain-code" in built else ""
    cfg["brain_vision"] = "aibrain-vision" if "aibrain-vision" in built else cfg.get("brain_vision", "")
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    say("5. config.json updated: main=" + cfg["local_model"] + ", fast=" + cfg["fast_model"])

    # 6. quick test of the main brain
    if "aibrain" in built:
        say("6. Testing the main brain...")
        body = json.dumps({"model": "aibrain", "stream": False, "think": False,
                           "messages": [{"role": "user", "content": "Reply with exactly: BRAIN OK /no_think"}],
                           "options": {"num_predict": 20}}).encode("utf-8")
        req = urllib.request.Request(OLLAMA + "/api/chat", data=body, headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                reply = json.loads(r.read().decode("utf-8")).get("message", {}).get("content", "")
            say("   Answer (" + str(round(time.time() - t0, 1)) + "s): " + reply.strip()[:200])
        except Exception as e:
            say("   Test failed: " + str(e))

    say("")
    say("DONE. Built: " + (", ".join(built) if built else "nothing") +
        ". Now start SuperAI again. Old config is in config.json.bak_fix_" + TS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
