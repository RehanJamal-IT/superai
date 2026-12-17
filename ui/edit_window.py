"""✂ Quick Edit - drag photos / videos in, type what you want, done. No AI brain needed (fast, offline)."""
import os
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QListWidget,
                               QPlainTextEdit, QFileDialog)


class _Sig(QObject):
    done = Signal(str)


class EditWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SuperAI - Quick Edit (photo + video, no AI needed)")
        self.resize(860, 700)
        self.setAcceptDrops(True)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            pass
        from tools import quick_edit as Q
        self.Q = Q
        self.sig = _Sig(); self.sig.done.connect(self._finished)
        v = QVBoxLayout(self)
        h = QLabel("✂  Quick Edit"); f = QFont(); f.setPointSize(13); f.setBold(True); h.setFont(f)
        v.addWidget(h)
        v.addWidget(QLabel("Drag photos / videos / music / .srt here (or click Add files). Then type what you want, or tap a quick button."))
        r = QHBoxLayout()
        self.b_add = QPushButton("➕ Add files"); self.b_add.clicked.connect(self.add)
        self.b_clear = QPushButton("🗑 Clear list"); self.b_clear.clicked.connect(lambda: self.files.clear())
        self.b_open = QPushButton("🗁 Open result folder"); self.b_open.clicked.connect(self.open_folder)
        for b in (self.b_add, self.b_clear, self.b_open):
            r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        self.files = QListWidget(); self.files.setMaximumHeight(130)
        v.addWidget(self.files)
        self.cmd = QLineEdit(); self.cmd.setPlaceholderText('e.g.  trim from 0:10 to 0:40     make black and white     resize 1080x1920     make vertical')
        self.cmd.returnPressed.connect(self.run)
        v.addWidget(self.cmd)
        grid = QHBoxLayout()
        self.b_run = QPushButton("▶ Do it"); self.b_run.clicked.connect(self.run)
        grid.addWidget(self.b_run)
        for label, text in (("📱 Vertical", "make vertical"), ("⚫ B&W", "black and white"), ("✨ Enhance", "enhance"),
                            ("⏩ 2x", "speed up 2x"), ("🔇 Mute", "mute"), ("🎞 GIF", "make gif"), ("📉 Compress", "compress")):
            b = QPushButton(label); b.clicked.connect(lambda _=False, t=text: self._quick(t)); grid.addWidget(b)
        v.addLayout(grid)
        self.out = QPlainTextEdit(); self.out.setReadOnly(True); self.out.setPlainText(Q.HELP)
        v.addWidget(self.out, 1)
        self.last = ""

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p and os.path.isfile(p):
                self._add_one(p)

    def _add_one(self, p):
        if p not in [self.files.item(i).text() for i in range(self.files.count())]:
            self.files.addItem(p)

    def add(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Photos / videos / music / srt", "",
                                             "Media (*.jpg *.jpeg *.png *.webp *.bmp *.gif *.mp4 *.mov *.mkv *.webm *.avi *.mp3 *.wav *.m4a *.srt)")
        for p in fs:
            self._add_one(p)

    def _quick(self, t):
        self.cmd.setText(t)
        self.run()

    def run(self):
        text = self.cmd.text().strip()
        files = [self.files.item(i).text() for i in range(self.files.count())]
        if not files:
            self.out.setPlainText("Add a file first (drag it here)."); return
        if not text:
            self.out.setPlainText("Type what you want, e.g. 'make black and white'."); return
        self.b_run.setEnabled(False)
        self.out.setPlainText("Working… (video edits can take a minute)")

        def go():
            try:
                self.sig.done.emit("OK|" + self.Q.run_command(text, files))
            except self.Q.NoMatch:
                self.sig.done.emit("NO|I did not recognise that. Try one of these:\n\n" + self.Q.HELP +
                                   "\n\n(You can also ask SuperAI in the chat - the AI brain handles unusual requests.)")
            except Exception as ex:
                self.sig.done.emit(f"ERR|{ex}")
        threading.Thread(target=go, daemon=True).start()

    def _finished(self, s):
        k, _, body = s.partition("|")
        self.b_run.setEnabled(True)
        self.out.setPlainText(body if k != "ERR" else "Error: " + body)
        if k == "OK":
            lines = [x for x in body.splitlines()[1:] if os.path.exists(x)]
            if lines:
                self.last = lines[-1]

    def open_folder(self):
        p = os.path.dirname(self.last) if self.last else (os.path.dirname(self.files.item(0).text()) if self.files.count() else "")
        if p:
            try:
                os.startfile(p)
            except Exception:
                self.out.setPlainText(p)
