"""Shared runtime state: stop button, UI hooks, event log."""
import threading


class Runtime:
    def __init__(self):
        self.stop_event = threading.Event()
        self.on_event = lambda kind, data: None   # set by UI: ("status"/"tool"/"result"/"answer"/"error", text)
        self.hide_ui = lambda: None               # set by UI
        self.show_ui = lambda: None
        self._ui_hidden = False

    _seen_err = {}

    def emit(self, kind, data):
        if kind == "error":                       # the same error again and again (e.g. "Google login expired") -> show once per 30 min
            import time as _t
            key = str(data)[:160]
            last = Runtime._seen_err.get(key, 0)
            if _t.time() - last < 1800:
                return
            Runtime._seen_err[key] = _t.time()
        try:
            self.on_event(kind, data)
        except Exception:
            pass

    def check_stop(self):
        if self.stop_event.is_set():
            raise StopRequested("Stopped by user")

    def screen_mode_on(self):
        from core.config import config
        if config["auto_minimize_for_screen"] and not self._ui_hidden:
            self._ui_hidden = True
            self.hide_ui()

    def screen_mode_off(self):
        if self._ui_hidden:
            self._ui_hidden = False
            self.show_ui()


class StopRequested(Exception):
    pass


runtime = Runtime()
