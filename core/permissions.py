"""Permission gate: folder sandbox + allow/ask/deny per action type + per-application permission."""
import os
import sys
import threading

from core.config import config, ROOT


class PermissionDenied(Exception):
    pass


# Requests that come from the PHONE (Telegram) run with remote.active = True: nobody is at the laptop to answer a
# popup, so anything that would ask is refused instead of waiting forever.
remote = threading.local()


# never from the phone, even if allowed on the laptop: mouse/keyboard, commands, installs, deleting, sending mail
REMOTE_NEVER = {"computer_control", "run_commands", "install_apps", "delete_files", "email_send"}


def _is_remote():
    return getattr(remote, "active", False)


class Permissions:
    def __init__(self):
        # ask_callback(category, summary) -> bool ; set by the UI
        self.ask_callback = None
        self.session_allowed = set()   # "allow for this session" answers
        self.session_apps = set()      # apps allowed for this session

    # ---------------- folders
    @staticmethod
    def _norm(p):
        return os.path.normcase(os.path.abspath(os.path.expandvars(os.path.expanduser(p))))

    def allowed_folders(self):
        folders = list(config["allowed_folders"]) + [ROOT]
        return [self._norm(f) for f in folders if f]

    def check_path(self, path):
        p = self._norm(path)
        for f in self.allowed_folders():
            f_sep = f if f.endswith(os.sep) else f + os.sep
            if p == f.rstrip(os.sep) or p.startswith(f_sep):
                return p
        raise PermissionDenied(
            f"'{path}' is outside your allowed folders {config['allowed_folders']}. "
            "Add the folder in Settings > Folders if you want me to use it.")

    # ---------------- actions
    def require(self, category, summary):
        if _is_remote() and category in REMOTE_NEVER:
            raise PermissionDenied(f"'{category}' is never allowed from the phone (safety). Do it at the laptop.")
        policy = config["permissions"].get(category, "ask")
        if category in ("install_apps", "email_send") and policy == "allow":
            policy = "ask"
        if policy == "deny":
            raise PermissionDenied(f"'{category}' is disabled in Settings.")
        if policy == "allow" or category in self.session_allowed:
            return True
        if _is_remote():
            raise PermissionDenied(f"'{category}' needs your approval on the laptop - not allowed from the phone. "
                                   f"(Do it at the laptop, or set it to 'allow' in Settings if you trust it.)")
        if self.ask_callback is None:
            raise PermissionDenied(f"Needs your permission ({category}) but no one is there to approve.")
        answer = self.ask_callback(category, summary)   # True / False / "session"
        if answer == "session":
            if category not in ("install_apps", "email_send"):
                self.session_allowed.add(category)
            return True
        if answer:
            return True
        raise PermissionDenied(f"You declined: {summary}")

    # ---------------- applications (Word, Excel, Outlook, MT5 ...)
    def app_policy(self, exe):
        exe = (exe or "").lower()
        return config["app_permissions"].get(exe, config["app_default"])

    def require_app(self, exe, summary):
        """
        Check permission to control an application. Returns True if a popup was shown
        (caller should re-focus the target window), False if no popup was needed.
        Policies: allow | ask (once, then session/always) | ask_each (every action) | deny
        """
        exe = (exe or "").lower()
        if not exe or exe in SELF_EXES:
            return False
        policy = self.app_policy(exe)
        if policy == "deny":
            raise PermissionDenied(f"You blocked SuperAI from using {exe} (Settings > Apps).")
        if policy == "allow" or (policy == "ask" and exe in self.session_apps):
            return False
        if _is_remote():
            raise PermissionDenied(f"Using {exe} needs your approval on the laptop - not allowed from the phone.")
        if self.ask_callback is None:
            raise PermissionDenied(f"Needs your permission to use {exe} but no one is there to approve.")
        kind = "app_each:" if policy == "ask_each" else "app:"
        answer = self.ask_callback(kind + exe, summary)
        if answer == "always" and policy == "ask":
            config.data["app_permissions"][exe] = "allow"
            config.save()
        elif answer == "never":
            config.data["app_permissions"][exe] = "deny"
            config.save()
            raise PermissionDenied(f"You blocked {exe}.")
        elif answer == "session" and policy == "ask":
            self.session_apps.add(exe)
        elif not answer:
            raise PermissionDenied(f"You declined: {summary}")
        return True


# SuperAI's own process names - never ask about ourselves
SELF_EXES = {"python.exe", "pythonw.exe", "superai.exe"}


# ---------------- which app owns a window?
def _exe_of_hwnd(hwnd):
    if sys.platform != "win32" or not hwnd:
        return "", ""
    import ctypes
    import psutil
    u32 = ctypes.windll.user32
    root = u32.GetAncestor(hwnd, 2) or hwnd          # GA_ROOT
    pid = ctypes.c_ulong()
    u32.GetWindowThreadProcessId(root, ctypes.byref(pid))
    buf = ctypes.create_unicode_buffer(512)
    u32.GetWindowTextW(root, buf, 512)
    try:
        name = psutil.Process(pid.value).name()
    except Exception:
        name = ""
    return name.lower(), buf.value


def foreground_app():
    """(exe, title, hwnd) of the active window."""
    if sys.platform != "win32":
        return "", "", 0
    import ctypes
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    exe, title = _exe_of_hwnd(hwnd)
    return exe, title, hwnd


def app_at(x, y):
    """(exe, title, hwnd) of the window under screen point x,y."""
    if sys.platform != "win32":
        return "", "", 0
    import ctypes
    from ctypes import wintypes
    hwnd = ctypes.windll.user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    root = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
    exe, title = _exe_of_hwnd(root)
    return exe, title, root


def refocus(hwnd):
    """Give focus back to the target window after a permission popup."""
    if sys.platform != "win32" or not hwnd:
        return
    import ctypes
    import time
    u32 = ctypes.windll.user32
    u32.keybd_event(0x12, 0, 0, 0)          # tap ALT so Windows allows the focus change
    u32.keybd_event(0x12, 0, 2, 0)
    u32.SetForegroundWindow(hwnd)
    time.sleep(0.3)


permissions = Permissions()
