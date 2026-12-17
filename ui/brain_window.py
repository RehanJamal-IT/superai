"""🧠 Brain Lab - test your brains, pick main / fast, and teach AIBrain with thumbs up / down."""
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget, QPlainTextEdit)


class _Sig(QObject):
    msg = Signal(str)
    done = Signal(str)


class BrainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SuperAI - Brain Lab")
        self.resize(980, 720)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            pass
        from tools import brain_lab as B
        self.B = B
        self.items = []
        self.sig = _Sig(); self.sig.msg.connect(self._append); self.sig.done.connect(self._done)
        v = QVBoxLayout(self)
        h = QLabel("🧠  Brain Lab"); f = QFont(); f.setPointSize(13); f.setBold(True); h.setFont(f)
        v.addWidget(h)
        top = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("Installed brains (Ollama):"))
        self.models = QListWidget(); self.models.setMaximumHeight(150)
        left.addWidget(self.models)
        r = QHBoxLayout()
        self.b_ref = QPushButton("🔄 Refresh"); self.b_ref.clicked.connect(self.refresh)
        self.b_bench = QPushButton("⏱ Test selected brain"); self.b_bench.clicked.connect(self.bench)
        self.b_main = QPushButton("⭐ Use as MAIN"); self.b_main.clicked.connect(lambda: self.use("main"))
        self.b_fast = QPushButton("⚡ Use as FAST"); self.b_fast.clicked.connect(lambda: self.use("fast"))
        for b in (self.b_ref, self.b_bench, self.b_main, self.b_fast):
            r.addWidget(b)
        left.addLayout(r)
        top.addLayout(left, 1)
        right = QVBoxLayout()
        self.cnt = QLabel("")
        right.addWidget(QLabel("Teach AIBrain - your recent conversations (click one, then 👍 or 👎):"))
        self.convs = QListWidget(); self.convs.setMaximumHeight(150); self.convs.currentRowChanged.connect(self.show_conv)
        right.addWidget(self.convs)
        r2 = QHBoxLayout()
        self.b_up = QPushButton("👍 Good answer - teach it"); self.b_up.clicked.connect(lambda: self.rate(True))
        self.b_dn = QPushButton("👎 Bad answer - never teach"); self.b_dn.clicked.connect(lambda: self.rate(False))
        r2.addWidget(self.b_up); r2.addWidget(self.b_dn)
        right.addLayout(r2)
        right.addWidget(self.cnt)
        top.addLayout(right, 1)
        v.addLayout(top)
        self.out = QPlainTextEdit(); self.out.setReadOnly(True)
        v.addWidget(self.out, 1)
        self.refresh()

    def _append(self, s):
        self.out.appendPlainText(s)

    def refresh(self):
        self.models.clear(); self.convs.clear()
        try:
            for m in self.B.models():
                self.models.addItem(m)
        except Exception as e:
            self.out.setPlainText(f"Ollama is not reachable: {e}")
        self.items = self.B.recent(40)
        for it in self.items:
            self.convs.addItem((it["user"] or "").replace("\n", " ")[:90])
        self.cnt.setText(f"Good examples saved for training: {self.B.count_curated()}   (a few hundred are needed to tune)")

    def show_conv(self, i):
        if 0 <= i < len(self.items):
            it = self.items[i]
            self.out.setPlainText("YOU:\n" + it["user"][:1500] + "\n\nAI:\n" + it["answer"][:2500])

    def rate(self, good):
        i = self.convs.currentRow()
        if i < 0 or i >= len(self.items):
            self.out.setPlainText("Click a conversation first."); return
        n = self.B.rate(self.items[i], good)
        self.cnt.setText(f"Good examples saved for training: {n}   (a few hundred are needed to tune)")
        self.out.appendPlainText("\n" + ("Saved as GOOD." if good else "Marked BAD - it will not be used."))

    def _sel(self):
        it = self.models.currentItem()
        return it.text() if it else None

    def bench(self):
        m = self._sel()
        if not m:
            self.out.setPlainText("Select a brain first."); return
        self.b_bench.setEnabled(False)
        self.out.setPlainText(f"Testing {m} (the first run loads the model - can take a minute)…")

        def go():
            try:
                b = self.B.bench(m, progress=lambda s: self.sig.msg.emit(s))
                self.sig.done.emit(self.B.bench_text(b))
            except Exception as e:
                self.sig.done.emit(f"Error: {e}")
        threading.Thread(target=go, daemon=True).start()

    def _done(self, s):
        self.b_bench.setEnabled(True)
        self.out.appendPlainText("\n" + s)

    def use(self, role):
        m = self._sel()
        if not m:
            self.out.setPlainText("Select a brain first."); return
        self.out.setPlainText(self.B.set_brain(role, m))
