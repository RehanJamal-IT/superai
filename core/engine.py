"""
Bundled AI engine (standalone install).

If the install folder contains  ollama\\ollama.exe  and  models\\ , SuperAI starts its OWN private Ollama
on port 11435 using those models - no Ollama install, no internet, and it does not clash with any other
Ollama on the PC. In the developer setup (no bundled folder) nothing changes: the normal Ollama is used.
"""
import os
import subprocess
import sys
import time

import requests

from core.config import ROOT, config

BUNDLED_EXE = os.path.join(ROOT, "ollama", "ollama.exe")
BUNDLED_MODELS = os.path.join(ROOT, "models")
BUNDLED_PORT = 11435
_proc = None


def bundled():
    return os.path.exists(BUNDLED_EXE)


def _alive(url):
    try:
        requests.get(url + "/api/tags", timeout=2)
        return True
    except Exception:
        return False


def start():
    """Start the bundled engine if present. Returns a short status text."""
    global _proc
    if not bundled():
        return "external Ollama"
    url = f"http://127.0.0.1:{BUNDLED_PORT}"
    config.data["ollama_url"] = url            # in memory only - not saved
    if _alive(url):
        return "bundled engine already running"
    env = dict(os.environ)
    env["OLLAMA_HOST"] = f"127.0.0.1:{BUNDLED_PORT}"
    if os.path.isdir(BUNDLED_MODELS):
        env["OLLAMA_MODELS"] = BUNDLED_MODELS
    env.setdefault("OLLAMA_FLASH_ATTENTION", "1")
    env.setdefault("OLLAMA_KV_CACHE_TYPE", "q8_0")
    env.setdefault("OLLAMA_MAX_LOADED_MODELS", "2")
    log = open(os.path.join(ROOT, "logs", "engine.log"), "a", encoding="utf-8", errors="replace")
    _proc = subprocess.Popen([BUNDLED_EXE, "serve"], env=env, cwd=os.path.dirname(BUNDLED_EXE),
                             stdout=log, stderr=log,
                             creationflags=0x08000000 if sys.platform == "win32" else 0)
    for _ in range(40):
        if _alive(url):
            return "bundled engine started"
        time.sleep(0.5)
    return "bundled engine is slow to start - see logs\\engine.log"


def stop():
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
        try:
            _proc.wait(8)
        except Exception:
            _proc.kill()
    _proc = None
