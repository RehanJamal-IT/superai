"""
Pepperstone MetaTrader 5 launcher for the SuperAI Markets window.

Every time you open Markets, SuperAI checks if the Pepperstone MT5 terminal is running.
  - running      -> nothing happens (never a second copy)
  - not running  -> it is started, and SuperAI re-connects to it for live prices

config.json keys (optional):
  "market_open_pepperstone": true      false = never open it automatically
  "pepperstone_path": ""               full path to terminal64.exe if it is in a special place
"""
import os
import subprocess
import threading
import time

from core.config import config

DEFAULT_PATHS = [
    r"C:\Program Files\Pepperstone MetaTrader 5\terminal64.exe",
    r"D:\Program Files\Pepperstone MetaTrader 5\terminal64.exe",
    r"C:\Program Files (x86)\Pepperstone MetaTrader 5\terminal64.exe",
]
_lock = threading.Lock()
_last_launch = 0.0


def find_terminal():
    """Full path of Pepperstone terminal64.exe, or ''."""
    p = (config.get("pepperstone_path", "") or "").strip().strip('"')
    if p and os.path.isfile(p):
        return p
    for c in DEFAULT_PATHS:
        if os.path.isfile(c):
            return c
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), r"D:\Program Files"):
        try:
            for d in os.listdir(root or ""):
                if "pepperstone" in d.lower():
                    exe = os.path.join(root, d, "terminal64.exe")
                    if os.path.isfile(exe):
                        return exe
        except Exception:
            pass
    return ""


def is_running(path=""):
    """True if the Pepperstone (or any, when path is unknown) MT5 terminal is already running."""
    want = os.path.normcase(path) if path else ""
    try:
        import psutil
        for proc in psutil.process_iter(["name", "exe"]):
            name = (proc.info.get("name") or "").lower()
            if name not in ("terminal64.exe", "terminal.exe"):
                continue
            exe = os.path.normcase(proc.info.get("exe") or "")
            if not want or not exe or exe == want or "pepperstone" in exe:
                return True
        return False
    except ImportError:
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq terminal64.exe", "/NH"], capture_output=True,
                                 text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            return "terminal64.exe" in out.lower()
        except Exception:
            return False


def _reconnect_prices():
    """Let tools.market attach to the freshly started terminal (it caches a failed connection for 60 s)."""
    try:
        from tools import market
        market._mt5_state.update(ok=None, t=0)
    except Exception:
        pass


def open_if_needed():
    """Open Pepperstone MT5 if it is not running. Returns (status, text) - status: open / started / off / missing / error."""
    global _last_launch
    if not config.get("market_open_pepperstone", True):
        return "off", "Pepperstone auto-open is off"
    with _lock:
        path = find_terminal()
        if not path:
            return "missing", "Pepperstone MT5 not found - set \"pepperstone_path\" in config.json"
        if is_running(path):
            return "open", "Pepperstone MT5 is open"
        if time.time() - _last_launch < 20:          # double click on Markets - it is still starting
            return "started", "Pepperstone MT5 is starting ..."
        try:
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            subprocess.Popen([path], cwd=os.path.dirname(path), close_fds=True, creationflags=flags)
            _last_launch = time.time()
        except Exception as e:
            return "error", f"Could not open Pepperstone MT5: {e}"
    for delay in (8, 20, 40):                        # MT5 needs a few seconds to log in
        threading.Timer(delay, _reconnect_prices).start()
    return "started", "Opening Pepperstone MT5 ..."
