"""Run INSIDE the frozen SuperAI.exe (SuperAI.exe --run-script selftest.py) to prove every part is packed."""
import importlib
import sys
import traceback

ok = True
for mod in ("PySide6.QtWidgets", "pyqtgraph", "duckdb", "pandas", "numpy", "requests", "pypdf", "docx", "openpyxl",
            "pptx", "bs4", "trafilatura", "ddgs", "feedparser", "yfinance", "mss", "PIL", "pyautogui", "pyperclip",
            "pygetwindow", "psutil", "send2trash", "markdown", "matplotlib", "cv2"):
    try:
        importlib.import_module(mod)
        print("OK  ", mod)
    except Exception as e:
        ok = False
        print("FAIL", mod, e)
for mod in ("edge_tts", "rapidocr_onnxruntime", "pywinauto", "win32com.client", "MetaTrader5", "pynput"):
    try:
        importlib.import_module(mod)
        print("OK  ", mod)
    except Exception as e:
        print("WARN", mod, e, "(optional feature)")
try:
    from tools import registry
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        registry.load_all()
    print(buf.getvalue(), end="")
    if "could not load" in buf.getvalue():
        ok = False
    import docx, pptx  # noqa: E401  - also check their built-in templates are packed
    docx.Document()
    pptx.Presentation()
    import core.agent  # noqa: F401
    import ui.main_window  # noqa: F401
    print(f"OK   SuperAI tools loaded: {len(registry.TOOLS)}")
except Exception:
    ok = False
    traceback.print_exc()
import os as _os
print("OK   eSpeak NG (offline Urdu voice)" if _os.path.isfile(_os.path.join(_os.path.dirname(sys.executable), "espeak", "espeak-ng.exe"))
      else "WARN eSpeak NG not packed - offline Urdu voice will be off")
print("SELFTEST", "PASSED" if ok else "FAILED")
sys.exit(0 if ok else 1)
