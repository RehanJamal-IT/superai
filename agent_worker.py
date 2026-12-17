"""
SuperAI Worker - runs ONE job in its own separate program window, with its own AI brain, so the
main SuperAI stays light and stable. Launched by SuperAI (a "Run as program" button).

    python agent_worker.py --job 4                      (a saved 24/7 Agent, SAFE mode)
    python agent_worker.py --run backtest --args "{...}" (a heavy task from tools/heavy_tasks)

Agent runs are SAFE (unattended) mode: read / monitor / prepare only. Heavy tasks are user-triggered
(you clicked the button), so they run normally and will ask for permission in their own window if needed.
"""
import argparse
import json
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import core.dbfix  # noqa: F401  (no more 'database is locked')

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)


class Bridge(QObject):
    line = Signal(str, str)
    done = Signal(str)


class WorkerWindow(QWidget):
    def __init__(self, title, subtitle, runner):
        super().__init__()
        self.runner = runner
        self.bridge = Bridge()
        self.bridge.line.connect(self._add)
        self.bridge.done.connect(self._finished)

        self.setWindowTitle(f"SuperAI - {title}")
        self.resize(780, 560)
        lay = QVBoxLayout(self)
        head = QLabel(f"🤖  {title}")
        f = QFont(); f.setPointSize(13); f.setBold(True); head.setFont(f)
        lay.addWidget(head)
        self.sub = QLabel(subtitle)
        self.sub.setStyleSheet("color:#8a8f98;")
        lay.addWidget(self.sub)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setStyleSheet("background:#0e1116;color:#d4d7dd;font-family:Consolas,monospace;font-size:12px;")
        lay.addWidget(self.log, 1)
        row = QHBoxLayout()
        self.stop_btn = QPushButton("⏹ Stop"); self.stop_btn.clicked.connect(self._stop)
        self.close_btn = QPushButton("Close"); self.close_btn.clicked.connect(self.close)
        self.close_btn.setEnabled(False)
        row.addStretch(1); row.addWidget(self.stop_btn); row.addWidget(self.close_btn)
        lay.addLayout(row)
        self._start()

    def _start(self):
        from core.runtime import runtime
        runtime.on_event = lambda kind, data: self.bridge.line.emit(kind, str(data))

        def work():
            try:
                ans = self.runner()
            except Exception as e:
                ans = f"(error: {e})"
            self.bridge.done.emit(ans or "(done)")

        threading.Thread(target=work, daemon=True).start()

    def _stop(self):
        try:
            from core.runtime import runtime
            runtime.stop_event.set()
        except Exception:
            pass
        self.stop_btn.setEnabled(False)
        self.sub.setText("stopping…")

    _ICON = {"status": "•", "tool": "→", "result": "  ", "thought": "💭", "answer": "✅",
             "error": "⚠", "alert": "🔔"}

    def _add(self, kind, text):
        if kind == "result" and len(text) > 600:
            text = text[:600] + " …"
        self.log.appendPlainText(f"{self._ICON.get(kind, '•')} {text}")
        sb = self.log.verticalScrollBar(); sb.setValue(sb.maximum())

    def _finished(self, answer):
        self._add("answer", "DONE")
        self.sub.setText("finished")
        self.stop_btn.setEnabled(False)
        self.close_btn.setEnabled(True)


def _ask(category, summary):
    """Permission prompt shown inside the worker window (the user is here, they clicked the button)."""
    r = QMessageBox.question(None, "SuperAI permission", f"Allow this?\n\n{summary}\n({category})",
                             QMessageBox.Yes | QMessageBox.No)
    return r == QMessageBox.Yes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", type=int, default=0)
    ap.add_argument("--run", default="")
    ap.add_argument("--args", default="")
    a = ap.parse_args()

    app = QApplication(sys.argv)

    # ---- heavy task mode ----
    if a.run:
        from tools.heavy_tasks import TASKS
        task = TASKS.get(a.run)
        if not task:
            _err(app, f"Unknown task: {a.run}"); return
        try:
            kwargs = json.loads(a.args) if a.args else {}
        except Exception:
            kwargs = {}
        from core.permissions import permissions
        permissions.ask_callback = _ask            # user is present -> show prompts in this window
        win = WorkerWindow(task["label"], "Running in its own window — SuperAI stays free.",
                           lambda: str(task["fn"](**kwargs)))
        win.show(); sys.exit(app.exec())

    # ---- agent job mode ----
    from tools import agents as A
    job = A._get(A._seed(A._load()), a.job)
    if not job:
        _err(app, f"Agent #{a.job} not found."); return
    from core.config import config
    brain = (job.get("brain") or "").strip().lower()
    if brain in ("local", "cloud", "auto"):
        config.data["mode"] = brain                # in-memory only; does NOT change saved settings
    sub = f"Brain: {brain or 'default'}   ·   Safe mode (read / prepare only)   ·   SuperAI stays free."
    win = WorkerWindow(job["name"], sub, lambda: A.run_job(job))
    win.show(); sys.exit(app.exec())


def _err(app, msg):
    w = QWidget(); w.setWindowTitle("SuperAI Worker")
    v = QVBoxLayout(w); v.addWidget(QLabel(msg)); w.resize(380, 120); w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
