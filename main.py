"""SuperAI - start the desktop app.   python main.py   (or SuperAI.exe after build_exe.bat)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import core.dbfix  # noqa: F401  (no more 'database is locked')

# Standalone build: SuperAI.exe can run Python scripts itself (no Python install needed on the PC)
if len(sys.argv) >= 3 and sys.argv[1] == "--run-script":
    import runpy
    if sys.stdout is None or sys.stderr is None:          # windowed exe: reconnect output pipes
        try:
            import ctypes
            import msvcrt
            for handle_id, name in ((-11, "stdout"), (-12, "stderr")):
                h = ctypes.windll.kernel32.GetStdHandle(handle_id)
                if h and h != -1:
                    setattr(sys, name, open(msvcrt.open_osfhandle(h, 0), "w", encoding="utf-8", buffering=1))
        except Exception:
            pass
    sys.argv = sys.argv[2:]
    runpy.run_path(sys.argv[0], run_name="__main__")
    sys.exit(0)

# Restore from Google Drive (downloaded in IT desk > Connections) is put back BEFORE anything opens the databases
try:
    from tools import cloud_backup as _cb
    _kept = _cb.apply_pending()
    if _kept:
        print(f"[SuperAI] Restored from Google Drive. Old data kept in {_kept}")
except Exception as _e:
    print(f"[SuperAI] restore skipped: {_e}")

from vision import eyes  # noqa: F401  (sets DPI awareness before any window exists)
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow


def main():
    from core import engine
    engine.start()                     # bundled offline AI engine (only in the installed version)
    app = QApplication(sys.argv)
    app.setApplicationName("SuperAI")
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
