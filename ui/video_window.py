"""🎬 Video Studio - write a script, edit it, build an English YouTube video (voice + slides + subtitles)."""
import os
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QComboBox,
                               QPushButton, QPlainTextEdit, QFileDialog, QCheckBox)


class _Sig(QObject):
    done = Signal(str)


class VideoWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SuperAI - Video Studio (English YouTube)")
        self.resize(820, 700)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            pass
        from tools import video_studio as V
        self.V = V
        self.project = None
        self.sig = _Sig(); self.sig.done.connect(self._finished)

        v = QVBoxLayout(self)
        h = QLabel("🎬  Video Studio")
        f = QFont(); f.setPointSize(13); f.setBold(True); h.setFont(f)
        v.addWidget(h)
        v.addWidget(QLabel("1) Topic → AI writes a DRAFT.  2) YOU edit it (facts, your experience).  "
                           "3) Build.  Add your own screen recordings to the media folder for a better, safer video."))
        r = QHBoxLayout()
        self.topic = QLineEdit(); self.topic.setPlaceholderText("Topic, e.g. How to speed up a slow Windows 11 laptop")
        self.mins = QSpinBox(); self.mins.setRange(1, 20); self.mins.setValue(5); self.mins.setSuffix(" min")
        self.voice = QComboBox(); self.voice.addItems(V.VOICES)
        r.addWidget(self.topic, 1); r.addWidget(self.mins); r.addWidget(self.voice)
        v.addLayout(r)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Look:"))
        self.style = QComboBox(); self.style.addItems(["Clean (dark slides)", "Cartoon (bright, comic)"])
        self.avatar = QComboBox(); self.avatar.addItems(["No presenter", "Cartoon mascot (talks)", "My picture (creator)"])
        self.photo = QLabel("no picture"); self.photo.setStyleSheet("color:#9aa3b8")
        self.b_photo = QPushButton("🖼 Choose my picture"); self.b_photo.clicked.connect(self.pick_photo)
        self.cart = QCheckBox("Turn my picture into a cartoon"); self.cart.setChecked(True)
        for w in (self.style, self.avatar, self.b_photo, self.cart, self.photo):
            r1.addWidget(w)
        r1.addStretch(1)
        v.addLayout(r1)
        self.photo_path = ""
        r2 = QHBoxLayout()
        self.b_write = QPushButton("✍ Write script"); self.b_write.clicked.connect(self.write)
        self.b_save = QPushButton("💾 Save my edits"); self.b_save.clicked.connect(self.save)
        self.b_load = QPushButton("📂 Open project"); self.b_load.clicked.connect(self.load)
        self.b_media = QPushButton("🗁 Open folder"); self.b_media.clicked.connect(self.folder)
        for b in (self.b_write, self.b_save, self.b_load, self.b_media):
            r2.addWidget(b)
        v.addLayout(r2)
        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("Script appears here. Format:  TITLE / DESCRIPTION / TAGS, then  --- scene N  with "
                                    "SCREEN:, SAY:, HINT:  lines. Edit freely.")
        v.addWidget(self.box, 1)
        self.b_build = QPushButton("🎬 Build video (opens in its own program)")
        self.b_build.clicked.connect(self.build)
        v.addWidget(self.b_build)
        self.b_edit = QPushButton("📤 Send to pro editor (DaVinci / Kdenlive)")
        self.b_edit.clicked.connect(self.to_editor)
        v.addWidget(self.b_edit)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        v.addWidget(self.info)

    def _busy(self, on, msg=""):
        for b in (self.b_write, self.b_save, self.b_load, self.b_build):
            b.setEnabled(not on)
        self.info.setText(msg)

    def write(self):
        t = self.topic.text().strip()
        if not t:
            self.info.setText("Type a topic first."); return
        self._busy(True, "Writing draft… (local AI may take a minute)")

        def run():
            try:
                name, d = self.V.write_script(t, self.mins.value())
                self.project = name
                self.sig.done.emit("OK|" + self.V.script_to_text(d))
            except Exception as e:
                self.sig.done.emit(f"ERR|{e}")
        threading.Thread(target=run, daemon=True).start()

    def _finished(self, s):
        kind, _, body = s.partition("|")
        if kind == "OK":
            self.box.setPlainText(body)
            self._busy(False, f"Draft saved as project '{self.project}'. Read it, fix it, then Save and Build.")
        else:
            self._busy(False, "Error: " + body)

    def pick_photo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Your picture (your own face / logo)", "",
                                           "Pictures (*.png *.jpg *.jpeg *.webp)")
        if f:
            self.photo_path = f
            self.photo.setText(os.path.basename(f))
            self.avatar.setCurrentIndex(2)

    def _look(self):
        return {"style": "cartoon" if self.style.currentIndex() == 1 else "clean",
                "avatar": ["none", "cartoon", "photo"][self.avatar.currentIndex()],
                "photo": self.photo_path, "photo_cartoon": self.cart.isChecked()}

    def _apply_look(self, lk):
        self.style.setCurrentIndex(1 if lk.get("style") == "cartoon" else 0)
        self.avatar.setCurrentIndex({"none": 0, "cartoon": 1, "photo": 2}.get(lk.get("avatar"), 0))
        self.photo_path = lk.get("photo", "") or ""
        self.photo.setText(os.path.basename(self.photo_path) or "no picture")
        self.cart.setChecked(bool(lk.get("photo_cartoon", True)))

    def save(self):
        if not self.project:
            self.info.setText("Write or open a project first."); return
        try:
            d = self.V.load_script(self.project)
            d = self.V.text_to_script(self.box.toPlainText(), d)
            d["edited"] = True
            d["voice"] = self.voice.currentText()
            d["look"] = self._look()
            if d["look"]["avatar"] == "photo" and not self.photo_path:
                self.info.setText("Choose your picture first (or pick another presenter)."); return
            self.V.save_script(self.project, d)
            self.info.setText("Saved.")
        except Exception as e:
            self.info.setText(f"Save error: {e}")

    def load(self):
        try:
            root = self.V.root_dir()
            items = sorted([x for x in os.listdir(root) if os.path.isfile(os.path.join(root, x, "script.json"))],
                           key=lambda x: os.path.getmtime(os.path.join(root, x)), reverse=True)
            if not items:
                self.info.setText("No projects yet."); return
            self.project = items[0]
            dd = self.V.load_script(self.project)
            self._apply_look(dd.get("look") or {})
            self.box.setPlainText(self.V.script_to_text(dd))
            self.info.setText(f"Opened latest project '{self.project}'.")
        except Exception as e:
            self.info.setText(f"Open error: {e}")

    def folder(self):
        if not self.project:
            self.info.setText("Write or open a project first."); return
        p = self.V.project_dir(self.project)
        try:
            os.startfile(p)
        except Exception:
            self.info.setText(p)

    def build(self):
        if not self.project:
            self.info.setText("Write or open a project first."); return
        self.save()
        try:
            from tools.agents import launch_task
            launch_task("make_video", {"project": self.project, "voice": self.voice.currentText()})
            self.info.setText("Building in its own window. When it finishes, open the folder: final.mp4, "
                              "final.srt, thumbnail.png, upload.txt.")
        except Exception as e:
            self.info.setText(f"Could not start: {e}")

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
