"""Settings, Memory and Permission dialogs."""
import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QTabWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QWidget, QLineEdit,
                               QComboBox, QSpinBox, QCheckBox, QPushButton, QListWidget, QFileDialog, QLabel,
                               QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QInputDialog,
                               QDialogButtonBox, QTextBrowser)

from core.config import config

PERM_LABELS = {
    "read_files": "Read files in allowed folders",
    "write_files": "Create / edit files",
    "delete_files": "Delete files (Recycle Bin)",
    "web": "Use the internet",
    "computer_control": "Mouse, keyboard, screenshots",
    "run_commands": "Run PowerShell / Python",
    "install_apps": "Install / uninstall apps (always asks)",
    "email_read": "Read your email",
    "email_send": "Send email (always asks)",
}
ALWAYS_ASK = ("install_apps", "email_send")


class PermissionDialog(QDialog):
    """Returns via .answer: True (once), 'session', 'always', 'never' or False."""

    def __init__(self, category, summary, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SuperAI needs your permission")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.answer = False
        is_app = category.startswith(("app:", "app_each:"))
        each = category.startswith("app_each:")
        exe = category.split(":", 1)[1] if is_app else ""
        lay = QVBoxLayout(self)
        if is_app:
            head = f"🖥 Use application: <b>{exe}</b>"
            if each:
                head += "<br><small style='color:#e8b52a'>Protected app (e.g. trading) - asks before EVERY action</small>"
        else:
            head = f"🔐 {PERM_LABELS.get(category, category)}"
        lay.addWidget(QLabel(f"<h3>{head}</h3>"))
        box = QTextBrowser()
        box.setPlainText(summary)
        box.setMinimumSize(560, 140)
        lay.addWidget(box)
        row = QHBoxLayout()
        deny = QPushButton("Deny"); deny.clicked.connect(lambda: self._done(False)); row.addWidget(deny)
        if is_app and not each:
            never = QPushButton("Never allow this app"); never.clicked.connect(lambda: self._done("never"))
            row.addWidget(never)
        row.addStretch()
        if (is_app and not each) or (not is_app and category not in ALWAYS_ASK):
            sess = QPushButton("Allow for this session"); sess.clicked.connect(lambda: self._done("session"))
            row.addWidget(sess)
        if is_app and not each:
            always = QPushButton("Always allow this app"); always.clicked.connect(lambda: self._done("always"))
            row.addWidget(always)
        allow = QPushButton("Allow once"); allow.setObjectName("primary")
        allow.clicked.connect(lambda: self._done(True)); row.addWidget(allow)
        allow.setDefault(True)
        lay.addLayout(row)

    def _done(self, val):
        self.answer = val
        self.accept()


APP_POLICIES = ["allow", "ask", "ask_each", "deny"]


def _running_app_exes():
    """exe names of apps that currently have a visible window."""
    try:
        import pygetwindow as gw
        from core.permissions import _exe_of_hwnd
        exes = set()
        for w in gw.getAllWindows():
            if w.title.strip() and w.width > 50:
                exe, _ = _exe_of_hwnd(getattr(w, "_hWnd", 0))
                if exe:
                    exes.add(exe)
        return sorted(exes)
    except Exception:
        return []


class SettingsDialog(QDialog):
    def __init__(self, local_models, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SuperAI Settings")
        self.resize(640, 520)
        tabs = QTabWidget()
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)

        # --- Brain
        w = QWidget(); f = QFormLayout(w)
        self.mode = QComboBox(); self.mode.addItems(["local", "auto", "cloud"])
        self.mode.setCurrentText(config["mode"])
        f.addRow("Mode", self.mode)
        f.addRow(QLabel("<small>local = only your GPU &nbsp;•&nbsp; auto = local, cloud expert only when needed "
                        "&nbsp;•&nbsp; cloud = always cloud</small>"))
        self.local_model = self._editable_combo(local_models, config["local_model"])
        self.vision_model = self._editable_combo(local_models, config["local_vision_model"])
        self.embed_model = self._editable_combo(local_models, config["embed_model"])
        f.addRow("Thinking model", self.local_model)
        f.addRow("Vision model (eyes)", self.vision_model)
        f.addRow("Memory embedding model", self.embed_model)
        self.coding_model = self._editable_combo([""] + local_models, config.get("coding_model", ""))
        f.addRow("Coding model (optional)", self.coding_model)
        self.ollama_url = QLineEdit(config["ollama_url"]); f.addRow("Ollama URL", self.ollama_url)
        self.num_ctx = QSpinBox(); self.num_ctx.setRange(2048, 262144); self.num_ctx.setSingleStep(4096)
        self.num_ctx.setValue(config["num_ctx"]); f.addRow("Context size (tokens)", self.num_ctx)
        tabs.addTab(w, "🧠 Brain")

        # --- Cloud
        w = QWidget(); f = QFormLayout(w)
        self.cloud_provider = QComboBox(); self.cloud_provider.addItems(["anthropic", "openai", "gemini", "custom"])
        self.cloud_provider.setCurrentText(config["cloud_provider"]); f.addRow("Cloud expert", self.cloud_provider)
        self.fields = {}
        for key, label, secret in [("anthropic_api_key", "Claude API key", True), ("anthropic_model", "Claude model", False),
                                   ("openai_api_key", "OpenAI API key", True), ("openai_model", "OpenAI model", False),
                                   ("gemini_api_key", "Gemini API key", True), ("gemini_model", "Gemini model", False),
                                   ("custom_base_url", "Custom OpenAI-compatible URL", False),
                                   ("custom_api_key", "Custom API key", True), ("custom_model", "Custom model", False)]:
            e = QLineEdit(config[key])
            if secret:
                e.setEchoMode(QLineEdit.Password)
            self.fields[key] = e
            f.addRow(label, e)
        f.addRow(QLabel("<small>Keys are stored only in D:\\SuperAI\\config.json on this laptop.</small>"))
        tabs.addTab(w, "☁️ Cloud expert")

        # --- Email
        w = QWidget(); f = QFormLayout(w)
        self.email_addr = QLineEdit(config["email_address"]); f.addRow("Email address", self.email_addr)
        self.email_pw = QLineEdit(config["email_app_password"]); self.email_pw.setEchoMode(QLineEdit.Password)
        f.addRow("App Password", self.email_pw)
        self.imap = QLineEdit(config["imap_host"]); f.addRow("IMAP server", self.imap)
        self.smtp = QLineEdit(config["smtp_host"]); f.addRow("SMTP server", self.smtp)
        help_lbl = QLabel(
            "<small><b>Gmail:</b> 1) Turn on 2-Step Verification in your Google account. "
            "2) Open <a href='https://myaccount.google.com/apppasswords'>myaccount.google.com/apppasswords</a>, "
            "create one named <i>SuperAI</i>. 3) Paste the 16 letters here.<br>"
            "This is NOT your Gmail password. You can delete it any time on that page to cut access.<br>"
            "Outlook/Hotmail: IMAP outlook.office365.com, SMTP smtp.office365.com</small>")
        help_lbl.setOpenExternalLinks(True); help_lbl.setWordWrap(True); f.addRow(help_lbl)
        tabs.addTab(w, "📧 Email")

        # --- Apps
        w = QWidget(); v = QVBoxLayout(w)
        v.addWidget(QLabel("<b>Which applications may SuperAI control?</b> (mouse, keyboard, Excel/Word/Outlook)<br>"
                           "<small>allow = free &nbsp;•&nbsp; ask = asks first time (you can pick session/always) "
                           "&nbsp;•&nbsp; ask_each = asks before EVERY action (use for trading apps) "
                           "&nbsp;•&nbsp; deny = never</small>"))
        self.apps = QTableWidget(0, 2)
        self.apps.setHorizontalHeaderLabels(["Application (.exe)", "Permission"])
        self.apps.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for exe, pol in sorted(config["app_permissions"].items()):
            self._add_app_row(exe, pol)
        v.addWidget(self.apps)
        row = QHBoxLayout()
        add_run = QPushButton("＋ Add from open apps…"); add_run.clicked.connect(self._add_running_app)
        add_name = QPushButton("＋ Add by name…"); add_name.clicked.connect(self._add_app_by_name)
        rem_app = QPushButton("Remove selected"); rem_app.clicked.connect(
            lambda: [self.apps.removeRow(r) for r in sorted({i.row() for i in self.apps.selectedIndexes()}, reverse=True)])
        row.addWidget(add_run); row.addWidget(add_name); row.addWidget(rem_app); row.addStretch()
        row.addWidget(QLabel("Apps not in list:"))
        self.app_default = QComboBox(); self.app_default.addItems(["ask", "deny"])
        self.app_default.setCurrentText(config["app_default"]); row.addWidget(self.app_default)
        v.addLayout(row)
        tabs.addTab(w, "🖥 Apps")

        # --- Folders
        w = QWidget(); v = QVBoxLayout(w)
        v.addWidget(QLabel("The AI can only touch files inside these folders:"))
        self.folders = QListWidget(); self.folders.addItems(config["allowed_folders"]); v.addWidget(self.folders)
        row = QHBoxLayout()
        add = QPushButton("Add folder…"); rem = QPushButton("Remove selected")
        add.clicked.connect(self._add_folder); rem.clicked.connect(lambda: [self.folders.takeItem(self.folders.row(i))
                                                                             for i in self.folders.selectedItems()])
        row.addWidget(add); row.addWidget(rem); row.addStretch(); v.addLayout(row)
        tabs.addTab(w, "📁 Folders")

        # --- Permissions
        w = QWidget(); f = QFormLayout(w)
        self.perm = {}
        for k, label in PERM_LABELS.items():
            c = QComboBox()
            c.addItems(["ask", "deny"] if k in ALWAYS_ASK else ["allow", "ask", "deny"])
            c.setCurrentText(config["permissions"].get(k, "ask"))
            self.perm[k] = c
            f.addRow(label, c)
        tabs.addTab(w, "🔐 Permissions")

        # --- Agent
        w = QWidget(); f = QFormLayout(w)
        self.name = QLineEdit(config["assistant_name"]); f.addRow("Assistant name", self.name)
        self.user = QLineEdit(config["user_name"]); f.addRow("Your name", self.user)
        self.user_role = QLineEdit(config.get("user_role", "")); self.user_role.setPlaceholderText("e.g. IT Manager")
        f.addRow("Your job title", self.user_role)
        self.company = QLineEdit(config.get("company_name", "")); self.company.setPlaceholderText("your company")
        f.addRow("Company", self.company)
        self.location = QLineEdit(config.get("user_location", "")); self.location.setPlaceholderText("e.g. Dubai, UAE")
        f.addRow("Location", self.location)
        self.background = QLineEdit(config.get("user_background", ""))
        self.background.setPlaceholderText("optional: anything SuperAI should always know about you")
        f.addRow("About you", self.background)
        self.steps = QSpinBox(); self.steps.setRange(5, 500); self.steps.setValue(config["max_steps"])
        f.addRow("Max steps per task", self.steps)
        self.minimize = QCheckBox("Hide SuperAI window while working on the screen")
        self.minimize.setChecked(config["auto_minimize_for_screen"]); f.addRow(self.minimize)
        tabs.addTab(w, "⚙️ Agent")

        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    @staticmethod
    def _editable_combo(items, current):
        c = QComboBox(); c.setEditable(True); c.addItems(items); c.setCurrentText(current)
        return c

    def _add_app_row(self, exe, pol):
        r = self.apps.rowCount()
        self.apps.insertRow(r)
        self.apps.setItem(r, 0, QTableWidgetItem(exe))
        c = QComboBox(); c.addItems(APP_POLICIES); c.setCurrentText(pol)
        self.apps.setCellWidget(r, 1, c)

    def _existing_apps(self):
        return {self.apps.item(r, 0).text().lower() for r in range(self.apps.rowCount())}

    def _add_running_app(self):
        exes = [e for e in _running_app_exes() if e not in self._existing_apps()]
        if not exes:
            QMessageBox.information(self, "Apps", "No new open apps found. Open the app first, or add it by name.")
            return
        exe, ok = QInputDialog.getItem(self, "Add app", "Open applications:", exes, 0, False)
        if ok and exe:
            self._add_app_row(exe, "allow")

    def _add_app_by_name(self):
        exe, ok = QInputDialog.getText(self, "Add app", "Program file name, e.g. EXCEL.EXE, WINWORD.EXE, "
                                                       "OUTLOOK.EXE, terminal64.exe (MT5), chrome.exe:")
        exe = (exe or "").strip().lower()
        if ok and exe:
            if not exe.endswith(".exe"):
                exe += ".exe"
            if exe not in self._existing_apps():
                self._add_app_row(exe, "allow")

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Allow folder")
        if d:
            self.folders.addItem(d.replace("/", "\\"))

    def save(self):
        d = config.data
        d["mode"] = self.mode.currentText()
        d["local_model"] = self.local_model.currentText().strip()
        d["local_vision_model"] = self.vision_model.currentText().strip()
        d["embed_model"] = self.embed_model.currentText().strip()
        d["coding_model"] = self.coding_model.currentText().strip()
        d["ollama_url"] = self.ollama_url.text().strip()
        d["num_ctx"] = self.num_ctx.value()
        d["cloud_provider"] = self.cloud_provider.currentText()
        for k, e in self.fields.items():
            d[k] = e.text().strip()
        d["email_address"] = self.email_addr.text().strip()
        d["email_app_password"] = self.email_pw.text().strip()
        d["imap_host"] = self.imap.text().strip() or "imap.gmail.com"
        d["smtp_host"] = self.smtp.text().strip() or "smtp.gmail.com"
        d["app_permissions"] = {self.apps.item(r, 0).text().lower(): self.apps.cellWidget(r, 1).currentText()
                                for r in range(self.apps.rowCount())}
        d["app_default"] = self.app_default.currentText()
        d["allowed_folders"] = [self.folders.item(i).text() for i in range(self.folders.count())]
        d["permissions"] = {k: c.currentText() for k, c in self.perm.items()}
        d["assistant_name"] = self.name.text().strip() or "SuperAI"
        d["user_name"] = self.user.text().strip()
        d["user_role"] = self.user_role.text().strip()
        d["company_name"] = self.company.text().strip()
        d["user_location"] = self.location.text().strip()
        d["user_background"] = self.background.text().strip()
        d["max_steps"] = self.steps.value()
        d["auto_minimize_for_screen"] = self.minimize.isChecked()
        config.save()
        self.accept()


class MemoryDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        from memory.db import memory
        self.memory = memory
        self.setWindowTitle("SuperAI Memory")
        self.resize(900, 560)
        lay = QVBoxLayout(self)
        self.stats = QLabel(); lay.addWidget(self.stats)
        row = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search memory…")
        self.search.returnPressed.connect(self.refresh)
        add = QPushButton("＋ Add fact"); add.clicked.connect(self.add)
        dele = QPushButton("Delete selected"); dele.clicked.connect(self.delete)
        row.addWidget(self.search); row.addWidget(add); row.addWidget(dele)
        lay.addLayout(row)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["id", "Topic", "Content", "Source / date"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        lay.addWidget(self.table)
        self.refresh()

    def refresh(self):
        q = self.search.text().strip()
        rows = self.memory.search_knowledge(q, 200) if q else self.memory.list_knowledge()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            date = datetime.date.fromtimestamp(r["created"]).isoformat() if r.get("created") else ""
            for j, val in enumerate([str(r["id"]), r["topic"], r["content"][:300], f"{r.get('source', '')[:60]} {date}"]):
                self.table.setItem(i, j, QTableWidgetItem(val))
        self.stats.setText(" • ".join(f"{k}: {v}" for k, v in self.memory.stats().items()))

    def add(self):
        topic, ok = QInputDialog.getText(self, "Add fact", "Topic:")
        if not ok or not topic:
            return
        content, ok = QInputDialog.getMultiLineText(self, "Add fact", "What should SuperAI remember?")
        if ok and content:
            self.memory.add_knowledge(topic, content, "manual")
            self.refresh()

    def delete(self):
        ids = {int(self.table.item(i.row(), 0).text()) for i in self.table.selectedIndexes()}
        if ids and QMessageBox.question(self, "Delete", f"Delete {len(ids)} entries?") == QMessageBox.Yes:
            for kid in ids:
                self.memory.delete_knowledge(kid)
            self.refresh()
