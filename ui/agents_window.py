"""🤖 Agents (24/7) - manage always-on background tasks: add/edit/run, see last results."""
import threading

from PySide6.QtCore import Qt, QTimer, QTime
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QLineEdit,
                               QPlainTextEdit, QTextBrowser, QSplitter, QDialog, QFormLayout, QDialogButtonBox,
                               QSpinBox, QTimeEdit, QCheckBox, QMessageBox)

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT


class JobDialog(QDialog):
    def __init__(self, parent=None, j=None):
        super().__init__(parent)
        self.setWindowTitle("Agent task")
        self.resize(560, 460)
        j = j or {}
        f = QFormLayout(self)
        self.name = QLineEdit(j.get("name", ""))
        self.instr = QPlainTextEdit(j.get("instruction", ""))
        self.instr.setPlaceholderText("What should SuperAI do automatically? e.g. "
                                      "'Check my inbox and tell me the important emails I must reply to.'")
        self.instr.setMinimumHeight(120)
        self.mode = QComboBox(); self.mode.addItems(["Every N minutes", "Daily at a time"])
        self.every = QSpinBox(); self.every.setRange(1, 1440); self.every.setValue(int(j.get("every_min") or 30))
        self.at = QTimeEdit(); self.at.setDisplayFormat("HH:mm")
        at = j.get("at") or "09:00"
        try:
            h, m = at.split(":"); self.at.setTime(QTime(int(h), int(m)))
        except Exception:
            self.at.setTime(QTime(9, 0))
        if j.get("at"):
            self.mode.setCurrentIndex(1)
        self.mode.currentIndexChanged.connect(self._mode)
        self.weekdays = QCheckBox("Weekdays only (Mon-Fri)")
        self.weekdays.setChecked(bool(j.get("weekdays_only")))
        self.notify = QCheckBox("Send the result to my phone (Telegram)")
        self.notify.setChecked(j.get("notify_phone", True))
        self.enabled = QCheckBox("Enabled (run automatically)")
        self.enabled.setChecked(j.get("enabled", True))
        self.brain = QComboBox()
        self._brain_vals = ["", "local", "cloud", "auto"]
        self.brain.addItems(["Default (SuperAI setting)", "Local only (your GPU)",
                             "Cloud expert (needs API key)", "Auto (local, cloud if needed)"])
        try:
            self.brain.setCurrentIndex(self._brain_vals.index(j.get("brain") or ""))
        except Exception:
            self.brain.setCurrentIndex(0)

        f.addRow("Name", self.name)
        f.addRow("Instruction", self.instr)
        f.addRow("Schedule", self.mode)
        f.addRow("Every (minutes)", self.every)
        f.addRow("Daily at", self.at)
        f.addRow("", self.weekdays)
        f.addRow("", self.notify)
        f.addRow("", self.enabled)
        f.addRow("AI brain", self.brain)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)
        self._mode()

    def _mode(self):
        daily = self.mode.currentIndex() == 1
        self.at.setEnabled(daily); self.every.setEnabled(not daily)

    def values(self):
        daily = self.mode.currentIndex() == 1
        return {
            "name": self.name.text().strip() or "Agent task",
            "instruction": self.instr.toPlainText().strip(),
            "every_min": 0 if daily else self.every.value(),
            "at": self.at.time().toString("HH:mm") if daily else "",
            "weekdays_only": self.weekdays.isChecked(),
            "notify_phone": self.notify.isChecked(),
            "enabled": self.enabled.isChecked(),
            "brain": self._brain_vals[self.brain.currentIndex()],
        }


class AgentsWindow(QWidget):
    def __init__(self):
        super().__init__()
        from tools import agents
        self.A = agents
        self._timers = []
        self.setWindowTitle("SuperAI Agents (24/7)")
        self.resize(1050, 680)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            pass
        v = QVBoxLayout(self)
        info = QLabel("Always-on tasks SuperAI runs for you automatically — while this PC is on and SuperAI is open. "
                      "Background runs can read, monitor and report (and alert your phone); anything that changes "
                      "things is blocked while you're away, for safety.")
        info.setWordWrap(True); info.setStyleSheet(f"color:{GREY}")
        v.addWidget(info)

        row = QHBoxLayout()
        for text, fn, style in (("➕ Add agent", self.add, f"background:{GOLD};color:#111;font-weight:bold;padding:6px"),
                                ("✏ Edit", self.edit, ""), ("⏯ Enable/Disable", self.toggle, ""),
                                ("▶ Run now", self.run_now, f"background:{GREEN};color:#06240f;font-weight:bold"),
                                ("🚀 Run as program", self.run_as_program, f"background:#2d6cdf;color:#fff;font-weight:bold"),
                                ("🗑 Delete", self.remove, "")):
            b = QPushButton(text); b.clicked.connect(fn)
            if style:
                b.setStyleSheet(style)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        split = QSplitter(Qt.Horizontal)
        self.table = _table(["On", "Name", "Schedule", "Phone", "Last run", "Last result"])
        self.table.itemSelectionChanged.connect(self.show_detail)
        self.table.doubleClicked.connect(self.edit)
        split.addWidget(self.table)
        self.detail = QTextBrowser()
        split.addWidget(self.detail)
        split.setSizes([640, 400])
        v.addWidget(split, 1)

        self.rows = []
        self.refresh()
        t = QTimer(self); t.timeout.connect(self.refresh); t.start(15000)
        self._timers.append(t)

    def _bg(self, fn, done):
        out = {}

        def work():
            try:
                out["r"] = fn()
            except Exception as e:
                out["r"] = e
        th = threading.Thread(target=work, daemon=True); th.start()
        tm = QTimer(self)

        def check():
            if not th.is_alive():
                tm.stop(); done(out.get("r"))
        tm.timeout.connect(check); tm.start(300)
        self._timers.append(tm)

    def refresh(self):
        self.rows = self.A.jobs()
        t = self.table
        t.setRowCount(len(self.rows))
        for i, j in enumerate(self.rows):
            sch = (f"every {j['every_min']} min" if j.get("every_min")
                   else (f"daily {j['at']}" if j.get("at") else "manual"))
            if j.get("weekdays_only"):
                sch += " (Mon-Fri)"
            t.setItem(i, 0, _item("ON" if j["enabled"] else "off", GREEN if j["enabled"] else GREY, bold=True))
            t.item(i, 0).setData(Qt.UserRole, j["id"])
            t.setItem(i, 1, _item(j["name"], bold=True))
            t.setItem(i, 2, _item(sch))
            t.setItem(i, 3, _item("📱" if j.get("notify_phone") else ""))
            t.setItem(i, 4, _item(j.get("last_run") or "-", GREY))
            t.setItem(i, 5, _item((j.get("last_result") or "").replace("\n", " ")[:80], GREY))

    def _sel(self):
        r = self.table.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def show_detail(self):
        j = self._sel()
        if not j:
            self.detail.clear(); return
        esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
        self.detail.setHtml(f"<b style='color:{GOLD}'>{esc(j['name'])}</b><br>"
                            f"<span style='color:{GREY}'>{esc(j['instruction'])}</span><hr>"
                            f"<b>Last run:</b> {esc(j.get('last_run') or '-')}<br><br>{esc(j.get('last_result') or '(not run yet)')}")

    def add(self):
        d = JobDialog(self)
        if d.exec() == QDialog.Accepted:
            v = d.values()
            if not v["instruction"]:
                QMessageBox.information(self, "Add", "Please write what the agent should do."); return
            self.A.add_job(**v); self.refresh()

    def edit(self, *_):
        j = self._sel()
        if not j:
            return
        d = JobDialog(self, j)
        if d.exec() == QDialog.Accepted:
            self.A.update_job(j["id"], **d.values()); self.refresh()

    def toggle(self):
        j = self._sel()
        if j:
            self.A.toggle(j["id"], not j["enabled"]); self.refresh()

    def remove(self):
        j = self._sel()
        if j and QMessageBox.question(self, "Delete", f"Delete agent '{j['name']}'?") == QMessageBox.Yes:
            self.A.delete_job(j["id"]); self.refresh()

    def run_now(self):
        j = self._sel()
        if not j:
            QMessageBox.information(self, "Run", "Select an agent first."); return
        self.detail.setHtml(f"<p style='color:{GOLD}'>Running '{j['name']}'… (the agent is working, please wait)</p>")
        self._bg(lambda: self.A.run_now(j["id"]), lambda r: (self.refresh(), self.show_detail()))

    def run_as_program(self):
        j = self._sel()
        if not j:
            QMessageBox.information(self, "Run as program", "Select an agent first."); return
        r = self.A.launch_worker(j["id"])
        if r == "launched":
            QMessageBox.information(self, "Run as program",
                                    f"'{j['name']}' opened in its own window with its own AI brain.\n\n"
                                    "SuperAI stays free - you can keep working here.")
        else:
            QMessageBox.warning(self, "Run as program", f"Could not open it:\n{r}")

    def closeEvent(self, e):
        for t in self._timers:
            try:
                t.stop()
            except Exception:
                pass
        super().closeEvent(e)
