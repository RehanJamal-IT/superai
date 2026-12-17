"""🐱 Story Short - original cartoon-animal story for YouTube Shorts (vertical). Prompts for AI video tools + assembler."""
import os
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QPushButton,
                               QPlainTextEdit, QApplication, QComboBox, QMessageBox, QInputDialog, QLineEdit as _LE)


class _Sig(QObject):
    done = Signal(str)


class ShortWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SuperAI - Story Short (cartoon animal Shorts)")
        self.resize(860, 720)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            pass
        from tools import video_shorts as S
        self.S = S
        self.project = None
        self.sig = _Sig(); self.sig.done.connect(self._finished)
        v = QVBoxLayout(self)
        h = QLabel("🐱  Story Short"); f = QFont(); f.setPointSize(13); f.setBold(True); h.setFont(f)
        v.addWidget(h)
        v.addWidget(QLabel("1) Idea → AI writes an ORIGINAL story + prompts.  2) Make each clip in an AI video tool "
                           "(Kling, Hailuo, Veo, Sora…) and save as shot_01.mp4, shot_02.mp4…  3) Build: SuperAI joins "
                           "them into a 9:16 Short with captions + your music."))
        r = QHBoxLayout()
        self.idea = QLineEdit(); self.idea.setPlaceholderText("Idea, e.g. a clumsy monkey spills fruit, a white cat gives a sweet surprise")
        self.shots = QSpinBox(); self.shots.setRange(4, 12); self.shots.setValue(7); self.shots.setSuffix(" shots")
        r.addWidget(self.idea, 1); r.addWidget(self.shots)
        v.addLayout(r)
        r2 = QHBoxLayout()
        self.b_write = QPushButton("✍ Write story"); self.b_write.clicked.connect(self.write)
        self.b_save = QPushButton("💾 Save my edits"); self.b_save.clicked.connect(self.save)
        self.b_copy = QPushButton("📋 Copy prompts"); self.b_copy.clicked.connect(self.copy)
        self.b_load = QPushButton("📂 Open latest"); self.b_load.clicked.connect(self.load)
        self.b_dir = QPushButton("🗁 Open folder"); self.b_dir.clicked.connect(self.folder)
        for b in (self.b_write, self.b_save, self.b_copy, self.b_load, self.b_dir):
            r2.addWidget(b)
        v.addLayout(r2)
        r3 = QHBoxLayout()
        r3.addWidget(QLabel("🎥 AI clips:"))
        from tools import video_ai as A
        self.A = A
        self.model = QComboBox(); self.model.addItems(list(A.VIDEO_MODELS))
        self.aspect = QComboBox(); self.aspect.addItems(["9:16 Short (vertical)", "16:9 Movie (wide)"])
        self.secs = QSpinBox(); self.secs.setRange(3, 10); self.secs.setValue(5); self.secs.setSuffix(" s / shot")
        self.b_key = QPushButton("🔑 fal.ai key"); self.b_key.clicked.connect(self.set_key)
        self.b_gen = QPushButton("⚡ Generate AI clips (costs money)"); self.b_gen.clicked.connect(self.generate)
        for w in (self.model, self.aspect, self.secs, self.b_key, self.b_gen):
            r3.addWidget(w)
        v.addLayout(r3)
        self.box = QPlainTextEdit()
        v.addWidget(self.box, 1)
        self.b_build = QPushButton("🎞 Build video from the clips")
        self.b_build.clicked.connect(self.build)
        v.addWidget(self.b_build)
        self.b_edit = QPushButton("📤 Send to pro editor (DaVinci / Kdenlive)")
        self.b_edit.clicked.connect(self.to_editor)
        v.addWidget(self.b_edit)
        self.info = QLabel(""); self.info.setWordWrap(True)
        v.addWidget(self.info)

    def _busy(self, on, msg=""):
        for b in (self.b_write, self.b_save, self.b_load, self.b_build, self.b_gen):
            b.setEnabled(not on)
        self.info.setText(msg)

    def _bg(self, fn, busy):
        self._busy(True, busy)

        def run():
            try:
                self.sig.done.emit("OK|" + fn())
            except Exception as e:
                self.sig.done.emit(f"ERR|{e}")
        threading.Thread(target=run, daemon=True).start()

    def write(self):
        t = self.idea.text().strip()
        if not t:
            self.info.setText("Type an idea first."); return

        def fn():
            name, d = self.S.write_story(t, self.shots.value())
            self.project = name
            return "STORY|" + self.S.story_to_text(d)
        self._bg(fn, "Writing story… (local AI may take a minute)")

    def _finished(self, s):
        kind, _, body = s.partition("|")
        if kind != "OK":
            self._busy(False, "Error: " + body); return
        tag, _, rest = body.partition("|")
        if tag == "STORY":
            self.box.setPlainText(rest)
            self._busy(False, f"Story saved as '{self.project}'. Edit it, add your twist, Save, then copy the prompts.")
        else:
            self._busy(False, body)

    def save(self):
        if not self.project:
            self.info.setText("Write or open a story first."); return
        d = self.S.text_to_story(self.box.toPlainText(), self.S.load_story(self.project))
        d["edited"] = True
        self.S.save_story(self.project, d)
        self.info.setText("Saved. prompts.txt updated in the project folder.")

    def copy(self):
        if not self.project:
            self.info.setText("Write or open a story first."); return
        self.save()
        QApplication.clipboard().setText(self.S.prompts_text(self.S.load_story(self.project)))
        self.info.setText("Prompts copied. Paste them into your AI video tool, one shot at a time.")

    def load(self):
        root = self.S.V.root_dir()
        items = [x for x in os.listdir(root) if os.path.isfile(os.path.join(root, x, "short", "story.json"))]
        if not items:
            self.info.setText("No story projects yet."); return
        items.sort(key=lambda x: os.path.getmtime(os.path.join(root, x)), reverse=True)
        self.project = items[0]
        self.box.setPlainText(self.S.story_to_text(self.S.load_story(self.project)))
        self.info.setText(f"Opened '{self.project}'.")

    def folder(self):
        if not self.project:
            self.info.setText("Write or open a story first."); return
        p = self.S.short_dir(self.project)
        try:
            os.startfile(p)
        except Exception:
            self.info.setText(p)

    def _asp(self):
        return "9:16" if self.aspect.currentIndex() == 0 else "16:9"

    def set_key(self):
        k, ok = QInputDialog.getText(self, "fal.ai key", "Paste your fal.ai API key (stays on this laptop):",
                                     _LE.Password)
        if ok and k.strip():
            self.A.save_key(k)
            self.info.setText("Key saved on this laptop.")

    def generate(self):
        if not self.project:
            self.info.setText("Write or open a story first."); return
        if not self.A.get_key():
            self.info.setText("Click 🔑 fal.ai key first (make a free account at fal.ai, add a few dollars)."); return
        self.save()
        proj, label, asp, secs = self.project, self.model.currentText(), self._asp(), self.secs.value()
        n, usd = self.A.estimate(proj, label, secs)
        if QMessageBox.question(self, "Confirm cost",
                                f"This orders {n} pictures + {n} video clips of {secs}s with:\n{label}\n\n"
                                f"Estimated cost about ${usd:.2f} (prices change - check fal.ai).\n"
                                "Shots that already have a clip are skipped. Continue?") != QMessageBox.Yes:
            self.info.setText("Cancelled - nothing was bought."); return

        def fn():
            made, skipped, failed = self.A.generate_clips(proj, label, asp, secs)
            msg = f"AI clips made: {made}, skipped: {skipped}."
            if failed:
                msg += "\nFailed: " + "; ".join(f"shot {i}: {e}" for i, e in failed)
            return msg + "\nNow click Build."
        self._bg(fn, "Ordering clips… each takes 1-3 minutes. You can keep using SuperAI.")

    def build(self):
        if not self.project:
            self.info.setText("Write or open a story first."); return
        self.save()
        proj, asp = self.project, self._asp()

        def fn():
            final, made, missing, music, total = self.S.build_short(proj, aspect=asp)
            return (f"Short ready ({total:.0f}s, {made} real clips, {missing} placeholders):\n{final}\n\n"
                    + self.S.checklist(proj))
        self._bg(fn, "Building the vertical video…")
        self.box_note = True

    def to_editor(self):
        if not self.project:
            self.info.setText("Write or open a project first."); return
        try:
            from tools import video_export as X
            pack, n, secs, started, found = X.open_pack(self.project)
            msg = f"Packed {n} clips ({secs:.0f}s) in: {pack}  (folder opened). "
            if started:
                msg += f"Started {started} - import timeline.fcpxml there."
            else:
                msg += ("No pro editor found on this laptop. Run Install_Editor.bat (Kdenlive / Shotcut) or install the "
                        "free DaVinci Resolve from blackmagicdesign.com, then click this again.")
            self.info.setText(msg)
        except Exception as e:
            self.info.setText(f"Export error: {e}")
