"""
Claude-like extras for SuperAI:
  🎨 Style + custom instructions   (how SuperAI always answers you)
  ⭐ Prompts library               (save & reuse prompts)
  🗂 Projects                      (per-project instructions, like Claude Projects)
  🧩 Artifacts                     (preview / save code & HTML from the last answer)

Drop in  D:\\SuperAI\\ui\\extras.py  and wire the four buttons in main_window
(see the message from Claude).
"""
import os
import re
import tempfile
import webbrowser

from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
                               QPlainTextEdit, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QInputDialog, QFileDialog, QFormLayout, QDialogButtonBox, QWidget, QCheckBox, QGroupBox, QScrollArea)

from PySide6.QtCore import Qt
from core.config import config

Qt_ItemIsUserCheckable = Qt.ItemIsUserCheckable
Qt_Checked = Qt.Checked
Qt_Unchecked = Qt.Unchecked

try:
    from core.agent import STYLE_RULES
except Exception:
    STYLE_RULES = {"Default": ""}


# =============================================================== 🎨 Style
class StyleDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🎨 Writing style & custom instructions")
        self.resize(560, 460)
        v = QVBoxLayout(self)

        v.addWidget(QLabel("Answer style (applies to every reply):"))
        self.style = QComboBox()
        self.style.addItems(list(STYLE_RULES.keys()))
        self.style.setCurrentText(config.get("writing_style") or "Default")
        v.addWidget(self.style)

        v.addWidget(QLabel("Custom instructions - how SuperAI should always talk to you, what to "
                           "remember about you, what to avoid:"))
        self.ci = QPlainTextEdit(config.get("custom_instructions") or "")
        self.ci.setPlaceholderText("e.g. I am an IT Manager in Dubai. Keep answers practical and short. "
                                   "Reply in Urdu unless I write in English. Never ask for passwords.")
        v.addWidget(self.ci, 1)

        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save); bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def save(self):
        config.set("writing_style", self.style.currentText())
        config.set("custom_instructions", self.ci.toPlainText().strip())
        self.accept()


# =============================================================== ⭐ Prompts library
class PromptsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("⭐ Saved prompts")
        self.resize(560, 460)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Your reusable prompts. Select one and press Use to put it in the message box."))
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self.use)
        v.addWidget(self.list, 1)
        self.preview = QPlainTextEdit(); self.preview.setReadOnly(True); self.preview.setMaximumHeight(110)
        self.list.currentRowChanged.connect(self.show_preview)
        v.addWidget(self.preview)
        row = QHBoxLayout()
        for text, fn in (("➕ Add", self.add), ("✏ Edit", self.edit), ("🗑 Delete", self.delete),
                         ("➡ Use", self.use)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1)
        close = QPushButton("Close"); close.clicked.connect(self.accept); row.addWidget(close)
        v.addLayout(row)
        self.refresh()

    def _items(self):
        return list(config.get("saved_prompts") or [])

    def refresh(self):
        self.list.clear()
        for p in self._items():
            self.list.addItem(p.get("title") or (p.get("text", "")[:40]))

    def show_preview(self, i):
        items = self._items()
        self.preview.setPlainText(items[i].get("text", "") if 0 <= i < len(items) else "")

    def add(self):
        title, ok = QInputDialog.getText(self, "New prompt", "Title:")
        if not ok or not title.strip():
            return
        text, ok = QInputDialog.getMultiLineText(self, "New prompt", "Prompt text:")
        if not ok or not text.strip():
            return
        items = self._items(); items.append({"title": title.strip(), "text": text.strip()})
        config.set("saved_prompts", items); self.refresh()

    def edit(self):
        i = self.list.currentRow(); items = self._items()
        if not (0 <= i < len(items)):
            return
        text, ok = QInputDialog.getMultiLineText(self, "Edit prompt", "Prompt text:", items[i].get("text", ""))
        if ok:
            items[i]["text"] = text.strip(); config.set("saved_prompts", items); self.show_preview(i)

    def delete(self):
        i = self.list.currentRow(); items = self._items()
        if 0 <= i < len(items):
            items.pop(i); config.set("saved_prompts", items); self.refresh()

    def use(self):
        i = self.list.currentRow(); items = self._items()
        if 0 <= i < len(items):
            try:
                self.win.input.setPlainText(items[i].get("text", ""))
                self.win.input.setFocus()
            except Exception:
                pass
            self.accept()


# =============================================================== 🗂 Projects
class ProjectsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("🗂 Projects")
        self.resize(620, 480)
        v = QVBoxLayout(self)
        self.active_lbl = QLabel()
        v.addWidget(self.active_lbl)
        v.addWidget(QLabel("A project adds its own instructions/context to every answer while it is active "
                           "(like Claude Projects)."))
        self.list = QListWidget(); v.addWidget(self.list, 1)
        self.instr = QPlainTextEdit(); self.instr.setReadOnly(True); self.instr.setMaximumHeight(120)
        self.list.currentRowChanged.connect(self.show_instr)
        v.addWidget(self.instr)
        row = QHBoxLayout()
        for text, fn in (("➕ New", self.add), ("✏ Edit", self.edit), ("🗑 Delete", self.delete),
                         ("✅ Set active", self.activate), ("⛔ Clear active", self.clear_active)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1)
        close = QPushButton("Close"); close.clicked.connect(self.accept); row.addWidget(close)
        v.addLayout(row)
        self.refresh()

    def _items(self):
        return list(config.get("projects") or [])

    def refresh(self):
        self.list.clear()
        active = config.get("active_project") or ""
        for p in self._items():
            name = p.get("name", "")
            self.list.addItem(("✅ " if name == active else "") + name)
        self.active_lbl.setText("Active project: " + (active or "none"))

    def show_instr(self, i):
        items = self._items()
        self.instr.setPlainText(items[i].get("instructions", "") if 0 <= i < len(items) else "")

    def add(self):
        name, ok = QInputDialog.getText(self, "New project", "Project name:")
        if not ok or not name.strip():
            return
        instr, ok = QInputDialog.getMultiLineText(self, "New project",
                                                  "Instructions / context for this project:")
        if not ok:
            return
        items = self._items(); items.append({"name": name.strip(), "instructions": instr.strip()})
        config.set("projects", items); self.refresh()

    def edit(self):
        i = self.list.currentRow(); items = self._items()
        if not (0 <= i < len(items)):
            return
        instr, ok = QInputDialog.getMultiLineText(self, "Edit project", "Instructions / context:",
                                                  items[i].get("instructions", ""))
        if ok:
            items[i]["instructions"] = instr.strip(); config.set("projects", items); self.show_instr(i)

    def delete(self):
        i = self.list.currentRow(); items = self._items()
        if 0 <= i < len(items):
            nm = items[i].get("name", "")
            items.pop(i); config.set("projects", items)
            if config.get("active_project") == nm:
                config.set("active_project", "")
            self.refresh()

    def activate(self):
        i = self.list.currentRow(); items = self._items()
        if 0 <= i < len(items):
            config.set("active_project", items[i].get("name", "")); self.refresh()
            self._update_title()

    def clear_active(self):
        config.set("active_project", ""); self.refresh(); self._update_title()

    def _update_title(self):
        try:
            self.win.update_project_label()
        except Exception:
            pass


# =============================================================== 🧩 Artifacts
_CODE = re.compile(r"```([a-zA-Z0-9_+\-]*)\s*\n(.*?)```", re.S)
EXT = {"html": ".html", "htm": ".html", "python": ".py", "py": ".py", "javascript": ".js", "js": ".js",
       "css": ".css", "json": ".json", "sql": ".sql", "bash": ".sh", "sh": ".sh", "powershell": ".ps1",
       "ps1": ".ps1", "xml": ".xml", "csharp": ".cs", "cs": ".cs", "markdown": ".md", "md": ".md"}


def extract_blocks(text):
    out = []
    for lang, code in _CODE.findall(text or ""):
        out.append({"lang": (lang or "text").lower(), "code": code.strip()})
    return out


class ArtifactsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("🧩 Artifacts from the last answer")
        self.resize(720, 560)
        v = QVBoxLayout(self)
        self.blocks = extract_blocks(getattr(win, "_last_answer", "") or "")
        if not self.blocks:
            v.addWidget(QLabel("No code or HTML found in the last answer.\n"
                               "Ask SuperAI to write code or an HTML page, then open Artifacts."))
            close = QPushButton("Close"); close.clicked.connect(self.accept); v.addWidget(close)
            return
        v.addWidget(QLabel("Code / HTML blocks found in the last answer:"))
        self.list = QListWidget()
        for i, b in enumerate(self.blocks):
            self.list.addItem(f"[{i + 1}] {b['lang']}  ·  {len(b['code'].splitlines())} lines")
        self.list.currentRowChanged.connect(self.show_code)
        v.addWidget(self.list)
        self.code = QPlainTextEdit(); self.code.setReadOnly(True)
        self.code.setStyleSheet("font-family:Consolas,monospace")
        v.addWidget(self.code, 1)
        row = QHBoxLayout()
        self.b_prev = QPushButton("👁 Preview (HTML in browser)"); self.b_prev.clicked.connect(self.preview)
        self.b_save = QPushButton("💾 Save as file"); self.b_save.clicked.connect(self.save)
        self.b_copy = QPushButton("📋 Copy"); self.b_copy.clicked.connect(self.copy)
        row.addWidget(self.b_prev); row.addWidget(self.b_save); row.addWidget(self.b_copy)
        row.addStretch(1)
        close = QPushButton("Close"); close.clicked.connect(self.accept); row.addWidget(close)
        v.addLayout(row)
        self.list.setCurrentRow(0)

    def _sel(self):
        i = self.list.currentRow()
        return self.blocks[i] if 0 <= i < len(self.blocks) else None

    def show_code(self, i):
        b = self._sel()
        self.code.setPlainText(b["code"] if b else "")
        is_html = b and (b["lang"] in ("html", "htm") or "<html" in b["code"].lower() or "<!doctype" in b["code"].lower())
        self.b_prev.setEnabled(bool(is_html))

    def preview(self):
        b = self._sel()
        if not b:
            return
        try:
            f = os.path.join(tempfile.gettempdir(), "superai_artifact.html")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(b["code"])
            webbrowser.open("file:///" + f.replace("\\", "/"))
        except Exception as e:
            QMessageBox.warning(self, "Preview", str(e))

    def save(self):
        b = self._sel()
        if not b:
            return
        ext = EXT.get(b["lang"], ".txt")
        f, _ = QFileDialog.getSaveFileName(self, "Save artifact", "artifact" + ext, "All files (*.*)")
        if f:
            try:
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(b["code"])
                QMessageBox.information(self, "Saved", "Saved to:\n" + f)
            except Exception as e:
                QMessageBox.warning(self, "Save", str(e))

    def copy(self):
        b = self._sel()
        if not b:
            return
        try:
            from PySide6.QtGui import QGuiApplication
            QGuiApplication.clipboard().setText(b["code"])
        except Exception:
            pass


# =============================================================== 🔌 Connectors
class ConnectorEditDialog(QDialog):
    def __init__(self, parent, con=None):
        super().__init__(parent)
        self.setWindowTitle("Connector")
        self.con = con or {}
        f = QFormLayout(self)
        self.name = QLineEdit(self.con.get("name", ""))
        self.open = QLineEdit(self.con.get("open", ""))
        self.hint = QLineEdit(self.con.get("hint", ""))
        f.addRow("Name", self.name)
        f.addRow("Open (app name, path, or URL)", self.open)
        f.addRow("What it is for", self.hint)
        f.addRow(QLabel("Examples:\n  WhatsApp        -> WhatsApp\n  Chrome          -> Chrome\n"
                        "  Gmail           -> https://mail.google.com\n  A program       -> C:\\Path\\app.exe"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return {"name": self.name.text().strip(), "open": self.open.text().strip(),
                "hint": self.hint.text().strip(),
                "enabled": self.con.get("enabled", True)}


class ConnectorsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("🔌 Connectors")
        self.resize(660, 620)
        root = QVBoxLayout(self)

        # ---------------- Accounts (status + reconnect) ----------------
        acc_group = QGroupBox("Accounts — connected services")
        self.acc_layout = QVBoxLayout(acc_group)
        root.addWidget(acc_group)

        # ---------------- Apps (open & operate) ----------------
        app_group = QGroupBox("Apps SuperAI can open & operate for you")
        gl = QVBoxLayout(app_group)
        gl.addWidget(QLabel("Tick to turn on/off. e.g. ask 'send a WhatsApp to Mani that the server is back'."))
        self.list = QListWidget()
        self.list.itemChanged.connect(self._toggled)
        gl.addWidget(self.list, 1)
        row = QHBoxLayout()
        for text, fn in (("➕ Add", self.add), ("✏ Edit", self.edit), ("🗑 Remove", self.remove)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1)
        gl.addLayout(row)
        root.addWidget(app_group, 1)

        bottom = QHBoxLayout()
        rb = QPushButton("🔄 Refresh status"); rb.clicked.connect(self.refresh_accounts)
        bottom.addWidget(rb); bottom.addStretch(1)
        close = QPushButton("Close"); close.clicked.connect(self.accept); bottom.addWidget(close)
        root.addLayout(bottom)

        self._loading = False
        self.refresh_accounts()
        self.refresh_apps()

    # ---------- accounts ----------
    def refresh_accounts(self):
        # clear
        while self.acc_layout.count():
            it = self.acc_layout.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()
        try:
            from tools.connectors import account_connectors
            rows = account_connectors()
        except Exception as e:
            self.acc_layout.addWidget(QLabel("Could not read status: " + str(e)))
            return
        for name, ok, acc, how in rows:
            r = QHBoxLayout()
            dot = "🟢" if ok else "🔴"
            txt = f"{dot}  <b>{name}</b> — " + ("connected" + (f" as {acc}" if acc else "") if ok else "not connected")
            lbl = QLabel(txt); lbl.setTextFormat(Qt.RichText)
            r.addWidget(lbl, 1)
            if not ok and how:
                hint = QLabel(how); hint.setStyleSheet("color:#8a90a0"); r.addWidget(hint)
            btn = QPushButton("Reconnect" if not ok else "Re-check")
            btn.clicked.connect(lambda _=False, n=name: self._connect(n))
            r.addWidget(btn)
            wrap = QWidget(); wrap.setLayout(r)
            self.acc_layout.addWidget(wrap)

    def _connect(self, name):
        if name == "Gmail":
            self._connect_gmail()
        elif name == "Outlook":
            try:
                from tools import computer
                computer.open_app("Outlook")
                QMessageBox.information(self, "Outlook", "Opening Outlook. Sign in to your account, then press 🔄 Refresh.")
            except Exception as e:
                QMessageBox.warning(self, "Outlook", str(e))
        else:  # Google Drive / Microsoft 365 / Telegram -> the real sign-in lives in IT desk > Connections
            try:
                self.win.open_it()
            except Exception:
                pass
            QMessageBox.information(self, name,
                                   "Opening IT desk. Go to the Connections tab and sign in to " + name +
                                   ", then come back and press 🔄 Refresh.")
        self.refresh_accounts()

    def _connect_gmail(self):
        em, ok = QInputDialog.getText(self, "Gmail", "Your Gmail address:",
                                      text=config.get("email_address", "") or "")
        if not ok or not em.strip():
            return
        pw, ok = QInputDialog.getText(self, "Gmail",
                                      "16-letter App Password (myaccount.google.com/apppasswords):",
                                      QLineEdit.Password)
        if not ok or not pw.strip():
            return
        config.set("email_address", em.strip())
        config.set("email_app_password", pw.strip())
        try:
            from tools import email_tools
            m = email_tools._connect()
            try:
                m.logout()
            except Exception:
                pass
            QMessageBox.information(self, "Gmail", "✅ Connected as " + em.strip())
        except Exception as e:
            QMessageBox.warning(self, "Gmail", "Saved, but sign-in test failed:\n" + str(e))
        self.refresh_accounts()

    # ---------- apps ----------
    def _items(self):
        return list(config.get("connectors") or [])

    def refresh_apps(self):
        self._loading = True
        self.list.clear()
        for c in self._items():
            it = QListWidgetItem(f"{c.get('name','')}  —  {c.get('hint','')}")
            it.setFlags(it.flags() | Qt_ItemIsUserCheckable)
            it.setCheckState(Qt_Checked if c.get("enabled", True) else Qt_Unchecked)
            self.list.addItem(it)
        self._loading = False

    def _toggled(self, item):
        if self._loading:
            return
        i = self.list.row(item)
        items = self._items()
        if 0 <= i < len(items):
            items[i]["enabled"] = (item.checkState() == Qt_Checked)
            config.set("connectors", items)

    def add(self):
        d = ConnectorEditDialog(self)
        if d.exec() == QDialog.Accepted:
            vals = d.values()
            if vals["name"]:
                items = self._items(); items.append(vals); config.set("connectors", items); self.refresh_apps()

    def edit(self):
        i = self.list.currentRow(); items = self._items()
        if not (0 <= i < len(items)):
            return
        d = ConnectorEditDialog(self, items[i])
        if d.exec() == QDialog.Accepted:
            items[i] = d.values(); config.set("connectors", items); self.refresh_apps()

    def remove(self):
        i = self.list.currentRow(); items = self._items()
        if 0 <= i < len(items):
            items.pop(i); config.set("connectors", items); self.refresh_apps()
