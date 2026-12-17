"""Computer control: see the screen, mouse, keyboard, apps, windows, screen recording."""
import glob
import os
import subprocess
import sys
import threading
import time

from core.config import config, RECORDINGS_DIR
from core.permissions import permissions, foreground_app, app_at, refocus
from core.runtime import runtime
from tools.registry import tool
from vision import eyes


def _gui():
    import pyautogui
    pyautogui.FAILSAFE = True      # emergency stop: slam the mouse into the top-left corner
    pyautogui.PAUSE = 0.05
    return pyautogui


def _before(summary):
    permissions.require("computer_control", summary)
    runtime.check_stop()
    runtime.screen_mode_on()


def _app_ok(summary, x=None, y=None):
    """Per-app permission: checks the app under (x,y), or the active app for keyboard actions."""
    time.sleep(0.15)
    exe, title, hwnd = app_at(x, y) if x is not None else foreground_app()
    if permissions.require_app(exe, f"{summary}\nApp: {exe}\nWindow: {title}"):
        refocus(hwnd)          # popup took the focus - give it back to the target app
    return exe


def _after():
    time.sleep(float(config["screen_action_delay"]))
    return f" | active window now: '{eyes.active_window_title()}'"


# ---------------------------------------------------------------- seeing
@tool("Read the screen as text: active window, buttons/fields with their x,y and all visible text with x,y. "
      "Fast. Use this first to understand the screen.")
def take_screenshot():
    _before("Read the screen")
    return eyes.screen_summary()


@tool("Look at the screen with the vision model and answer a question about it "
      "(e.g. 'what is on screen?', 'is there an error message?', 'what does the chart show?').",
      {"question": ("string", "What you want to know about the screen")})
def look_at_screen(question="Describe what is on the screen in detail."):
    _before("Look at the screen")
    return eyes.describe(question)


@tool("Find something on screen by description and click it (e.g. 'Save button', 'File menu', "
      "'Chrome icon on the taskbar', 'the search box').",
      {"target": ("string", "What to click"),
       "button": ("string", "left | right (default left)"),
       "double": ("boolean", "double-click (default false)")})
def find_and_click(target, button="left", double=False):
    _before(f"Click '{target}'")
    loc = eyes.locate(target)
    if "error" in loc:
        return loc["error"] + " Try take_screenshot to see what is there, or scroll / open the right window."
    _app_ok(f"Click '{target}'", loc["x"], loc["y"])
    g = _gui()
    g.moveTo(loc["x"], loc["y"], duration=0.15)
    g.click(clicks=2 if double else 1, button=button or "left")
    return (f"Clicked '{loc['label']}' at {loc['x']},{loc['y']} (found by {loc['method']}, "
            f"confidence {loc['confidence']:.2f})" + _after())


@tool("Find where something is on screen without clicking. Returns x,y.",
      {"target": ("string", "What to find")})
def find_on_screen(target):
    _before(f"Find '{target}'")
    return str(eyes.locate(target))


# ---------------------------------------------------------------- mouse
@tool("Click at exact screen coordinates.",
      {"x": ("integer", "x pixel"), "y": ("integer", "y pixel"),
       "button": ("string", "left | right | middle"), "clicks": ("integer", "1 or 2")})
def click(x, y, button="left", clicks=1):
    _before(f"Click at {x},{y}")
    _app_ok(f"Click at {x},{y}", x, y)
    g = _gui()
    g.moveTo(int(x), int(y), duration=0.15)
    g.click(clicks=int(clicks or 1), button=button or "left")
    return f"Clicked {button} x{clicks} at {x},{y}" + _after()


@tool("Drag the mouse from one point to another (move files, sliders, select text).",
      {"x1": ("integer", ""), "y1": ("integer", ""), "x2": ("integer", ""), "y2": ("integer", "")})
def drag(x1, y1, x2, y2):
    _before(f"Drag {x1},{y1} -> {x2},{y2}")
    _app_ok(f"Drag {x1},{y1} -> {x2},{y2}", x1, y1)
    g = _gui()
    g.moveTo(int(x1), int(y1), duration=0.1)
    g.dragTo(int(x2), int(y2), duration=0.5, button="left")
    return "Dragged" + _after()


@tool("Scroll the mouse wheel. Positive = up, negative = down.",
      {"amount": ("integer", "e.g. -5 scrolls down"), "x": ("integer", "optional x"), "y": ("integer", "optional y")})
def scroll(amount, x=None, y=None):
    _before("Scroll")
    _app_ok(f"Scroll {amount}", x, y) if x is not None and y is not None else _app_ok(f"Scroll {amount}")
    g = _gui()
    if x is not None and y is not None:
        g.moveTo(int(x), int(y))
    g.scroll(int(amount) * 120)
    return f"Scrolled {amount}" + _after()


# ---------------------------------------------------------------- keyboard
@tool("Type text at the current cursor (any language/emoji supported).",
      {"text": ("string", "Text to type"), "press_enter": ("boolean", "press Enter after typing")})
def type_text(text, press_enter=False):
    _before(f"Type: {text[:60]}")
    _app_ok(f"Type text: {text[:300]}")
    g = _gui()
    if text.isascii() and len(text) < 200:
        g.write(text, interval=0.01)
    else:                                   # unicode / long text -> paste
        import pyperclip
        old = pyperclip.paste()
        pyperclip.copy(text)
        g.hotkey("ctrl", "v")
        time.sleep(0.2)
        pyperclip.copy(old)
    if press_enter:
        g.press("enter")
    return f"Typed {len(text)} chars" + _after()


@tool("Press a key or shortcut, e.g. 'enter', 'ctrl+s', 'alt+tab', 'win+r', 'ctrl+shift+esc'.",
      {"keys": ("string", "Key combo joined with +"), "times": ("integer", "repeat count (default 1)")})
def press_keys(keys, times=1):
    _before(f"Press {keys}")
    _app_ok(f"Press keys: {keys}")
    g = _gui()
    parts = [k.strip().lower().replace("windows", "win").replace("control", "ctrl") for k in keys.split("+")]
    for _ in range(int(times or 1)):
        if len(parts) == 1:
            g.press(parts[0])
        else:
            g.hotkey(*parts)
        time.sleep(0.08)
    return f"Pressed {keys}" + _after()


# ---------------------------------------------------------------- apps & windows
def _start_menu_shortcuts():
    dirs = [os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%AppData%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expanduser(r"~\Desktop"), os.path.expandvars(r"%Public%\Desktop")]
    out = []
    for d in dirs:
        out += glob.glob(os.path.join(d, "**", "*.lnk"), recursive=True)
    return out


def _lnk_target_exe(lnk):
    """exe file name a Start-menu shortcut points to (e.g. EXCEL.EXE), or ''."""
    try:
        import win32com.client
        target = win32com.client.Dispatch("WScript.Shell").CreateShortcut(lnk).TargetPath
        return os.path.basename(target).lower() if target.lower().endswith(".exe") else ""
    except Exception:
        return ""


@tool("Open an application by name (e.g. 'Excel', 'Chrome', 'Notepad', 'MetaTrader 5', 'Settings') "
      "or a file / folder path.",
      {"name": ("string", "App name or path")})
def open_app(name):
    _before(f"Open {name}")
    if os.path.exists(name):
        if name.lower().endswith((".exe", ".lnk")):
            exe = os.path.basename(name) if name.lower().endswith(".exe") else _lnk_target_exe(name)
            permissions.require_app(exe, f"Open application {name}")
        os.startfile(name)
        time.sleep(2)
        return f"Opened {name}" + _after()
    import difflib
    shortcuts = _start_menu_shortcuts()
    names = {os.path.splitext(os.path.basename(s))[0]: s for s in shortcuts}
    match = difflib.get_close_matches(name, list(names), n=1, cutoff=0.5)
    exact = [n for n in names if name.lower() in n.lower()]
    pick = exact[0] if exact else (match[0] if match else None)
    if pick:
        exe = _lnk_target_exe(names[pick]) or (pick.lower() + ".exe")
        permissions.require_app(exe, f"Open application '{pick}' ({exe})")
        os.startfile(names[pick])
        time.sleep(2.5)
        return f"Started '{pick}'" + _after()
    # fallback: Windows search via Start menu
    g = _gui()
    g.press("win")
    time.sleep(0.8)
    g.write(name, interval=0.02)
    time.sleep(1.2)
    g.press("enter")
    time.sleep(2.5)
    return f"Launched '{name}' via Start search" + _after()


@tool("List open windows.")
def list_windows():
    import pygetwindow as gw
    wins = [w for w in gw.getAllWindows() if w.title.strip() and w.width > 50]
    return "\n".join(f"- {w.title}  [{'min' if w.isMinimized else 'open'}] at {w.left},{w.top} {w.width}x{w.height}"
                     for w in wins) or "No windows."


@tool("Bring a window to the front (by part of its title). Can also maximize/minimize/close it.",
      {"title": ("string", "Part of the window title"),
       "action": ("string", "focus | maximize | minimize | close (default focus)")})
def focus_window(title, action="focus"):
    _before(f"{action} window '{title}'")
    import pygetwindow as gw
    wins = [w for w in gw.getAllWindows() if title.lower() in w.title.lower() and w.title.strip()]
    if not wins:
        return f"No window with '{title}' in the title."
    w = wins[0]
    from core.permissions import _exe_of_hwnd
    exe, _ = _exe_of_hwnd(getattr(w, "_hWnd", 0))
    permissions.require_app(exe, f"{action} window '{w.title}' ({exe})")
    if action == "close":
        w.close()
    elif action == "minimize":
        w.minimize()
    else:
        if w.isMinimized:
            w.restore()
        try:
            _gui().press("alt")      # Windows focus-steal workaround
            w.activate()
        except Exception:
            pass
        if action == "maximize":
            w.maximize()
    return f"{action}: '{w.title}'" + _after()


@tool("Wait some seconds (for pages / apps to load).", {"seconds": ("number", "Seconds")})
def wait(seconds=2):
    end = time.time() + float(seconds)
    while time.time() < end:
        runtime.check_stop()
        time.sleep(0.2)
    return f"Waited {seconds}s"


@tool("Read or set the clipboard.",
      {"set_text": ("string", "If given, put this text on the clipboard; otherwise read it")})
def clipboard(set_text=None):
    import pyperclip
    if set_text:
        permissions.require("computer_control", "Set clipboard")
        pyperclip.copy(set_text)
        return "Clipboard set."
    return pyperclip.paste()[:10000]


# ---------------------------------------------------------------- screen recording
class _Recorder:
    def __init__(self):
        self.thread, self.stop, self.path = None, threading.Event(), None

    def start(self, fps=10):
        import cv2
        import mss
        import numpy as np
        self.stop.clear()
        self.path = os.path.join(RECORDINGS_DIR, f"recording_{time.strftime('%Y%m%d_%H%M%S')}.mp4")

        def run():
            with mss.mss() as sct:
                mon = sct.monitors[1]
                w, h = mon["width"] // 2 * 2, mon["height"] // 2 * 2
                out = cv2.VideoWriter(self.path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                frame_t = 1.0 / fps
                while not self.stop.is_set():
                    t0 = time.time()
                    frame = np.array(sct.grab(mon))[:h, :w, :3]
                    out.write(np.ascontiguousarray(frame))
                    time.sleep(max(0, frame_t - (time.time() - t0)))
                out.release()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return self.path

    def end(self):
        if not self.thread:
            return None
        self.stop.set()
        self.thread.join(timeout=10)
        self.thread = None
        return self.path


recorder = _Recorder()


@tool("Start or stop recording the screen to an MP4 video (saved in SuperAI\\recordings).",
      {"action": ("string", "start | stop"), "fps": ("integer", "frames per second (default 10)")})
def screen_record(action, fps=10):
    permissions.require("computer_control", f"Screen recording {action}")
    if action == "start":
        if recorder.thread:
            return "Already recording."
        return f"Recording started -> {recorder.start(int(fps or 10))}"
    path = recorder.end()
    return f"Recording saved: {path}" if path else "Not recording."
