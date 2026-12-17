"""🕘 History window: every old chat (laptop + phone) and every task SuperAI did, with search, continue, export."""
import html
import os
import time

import markdown as md
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QTableWidget, QTableWidgetItem,
                               QAbstractItemView, QHeaderView, QLineEdit, QComboBox, QPushButton, QTextBrowser,
                               QSplitter, QLabel, QMessageBox, QInputDialog, QFileDialog, QCheckBox)

from core import history
from core.config import config, ROOT

GOLD, GREY, GREEN, RED = "#d4a017", "#9aa3b8", "#30a46c", "#e5484d"
SRC = {"desktop": "💻 Laptop", "phone": "📱 Telegram", "android": "🤖 Android app", "old": "🗄 Older"}
CSS = """
body { background:#0f1117; color:#e6e6e6; font-family:'Segoe UI'; font-size:10pt; }
.user { background:#1f3a5f; border-radius:8px; padding:6px 10px; margin:6px 0 6px 60px; }
.ai   { background:#171a23; border:1px solid #2a2f3d; border-radius:8px; padding:6px 10px; margin:6px 60px 6px 0; }
.who  { color:#d4a017; font-weight:bold; font-size:8.5pt; }
.tool { background:#12151d; border-left:3px solid #d4a017; padding:4px 8px; margin:4px 0; }
pre, code { background:#0b0d12; color:#9fe0a8; font-family:Consolas; }
"""


def _when(ts):
    if not ts:
        return ""
    d = time.localtime(ts)
    today = time.localtime()
    if d.tm_year == today.tm_year and d.tm_yday == today.tm_yday:
        return "Today " + time.strftime("%H:%M", d)
    if d.tm_year == today.tm_year and d.tm_yday == today.tm_yday - 1:
        return "Yesterday " + time.strftime("%H:%M", d)
    return time.strftime("%d %b %Y %H:%M", d)


def _item(text, color=None, data=None):
    it = QTableWidgetItem(str(text))
    if color:
        it.setForeground(QBrush(QColor(color)))
    if data is not None:
        it.setData(Qt.UserRole, data)
    return it


def _table(headers, stretch=1):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    h = t.horizontalHeader()
    for i in range(len(headers)):
        h.setSectionResizeMode(i, QHeaderView.Stretch if i == stretch else QHeaderView.ResizeToContents)
    return t


def _md(text):
    return md.markdown(text or "", extensions=["fenced_code", "tables", "nl2br"])


class HistoryWindow(QWidget):
    def __init__(self, on_continue=None, on_rerun=None, current_session=None):
        super().__init__()
        self.on_continue, self.on_rerun = on_continue, on_rerun
        self.current_session = current_session or (lambda: None)
        self.setWindowTitle("🕘 SuperAI History - chats and tasks")
        self.resize(1250, 780)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            pass
        v = QVBoxLayout(self)
        self.info = QLabel(); self.info.setStyleSheet(f"color:{GREY}")
        v.addWidget(self.info)
        self.tabs = QTabWidget(); v.addWidget(self.tabs, 1)
        self.tabs.addTab(self._chats_tab(), "💬 Chats")
        self.tabs.addTab(self._tasks_tab(), "🛠 Tasks")
        self._timer = QTimer(self); self._timer.timeout.connect(self._auto_refresh); self._timer.start(15000)
        self.refresh()

    # ------------------------------------------------------------------ chats
    def _chats_tab(self):
        w = QWidget(); v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.c_search = QLineEdit(); self.c_search.setPlaceholderText("🔍 Search in all chats (title and messages)…")
        self.c_search.returnPressed.connect(self.load_chats)
        self.c_src = QComboBox(); self.c_src.addItems(["All", "💻 Laptop", "📱 Telegram", "🤖 Android app", "🗄 Older"])
        self.c_src.currentIndexChanged.connect(self.load_chats)
        b = QPushButton("Search"); b.clicked.connect(self.load_chats)
        row.addWidget(self.c_search, 1); row.addWidget(self.c_src); row.addWidget(b)
        v.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.c_table = _table(["📌", "Chat", "From", "Messages", "Last used"])
        self.c_table.itemSelectionChanged.connect(self.show_chat)
        self.c_table.doubleClicked.connect(lambda *_: self.continue_chat())
        split.addWidget(self.c_table)
        right = QWidget(); rv = QVBoxLayout(right); rv.setContentsMargins(0, 0, 0, 0)
        self.c_title = QLabel("<i>Select a chat</i>"); rv.addWidget(self.c_title)
        self.c_view = QTextBrowser(); self.c_view.setOpenExternalLinks(True)
        self.c_view.document().setDefaultStyleSheet(CSS)
        rv.addWidget(self.c_view, 1)
        btns = QHBoxLayout()
        for text, fn, obj in [("▶ Continue this chat", self.continue_chat, "primary"), ("✏ Rename", self.rename_chat, None),
                              ("📌 Pin / unpin", self.pin_chat, None), ("💾 Export", self.export_chat, None),
                              ("🗑 Delete", self.delete_chat, "stop")]:
            bt = QPushButton(text); bt.clicked.connect(fn)
            if obj:
                bt.setObjectName(obj)
            btns.addWidget(bt)
        rv.addLayout(btns)
        split.addWidget(right)
        split.setSizes([560, 690])
        v.addWidget(split, 1)
        return w

    def _sel(self, table):
        r = table.currentRow()
        if r < 0:
            return None
        return table.item(r, 1).data(Qt.UserRole)

    def load_chats(self):
        keep = self._sel(self.c_table)
        src = ["", "desktop", "phone", "android", "old"][int(self.c_src.currentIndex())]
        rows = history.list_sessions(self.c_search.text().strip(), src)
        t = self.c_table
        t.blockSignals(True)
        t.setRowCount(0)
        cur = self.current_session()
        for s in rows:
            r = t.rowCount(); t.insertRow(r)
            title = s["title"] + ("   ◀ open now" if s["id"] == cur else "")
            t.setItem(r, 0, _item("📌" if s["pinned"] else ""))
            t.setItem(r, 1, _item(title, GOLD if s["id"] == cur else None, s["id"]))
            t.setItem(r, 2, _item(SRC.get(s["source"], s["source"]), GREY))
            t.setItem(r, 3, _item(s["n"]))
            t.setItem(r, 4, _item(_when(s["updated"]), GREY))
            if s["id"] == keep:
                t.selectRow(r)
        t.blockSignals(False)
        self._update_info()

    def show_chat(self):
        sid = self._sel(self.c_table)
        if not sid:
            return
        s = history.get_session(sid)
        if not s:
            return
        self.c_title.setText(f"<b style='color:{GOLD}'>{html.escape(s['title'])}</b>  "
                             f"<span style='color:{GREY}'>{SRC.get(s['source'], s['source'])} • started "
                             f"{_when(s['started'])}</span>")
        parts = []
        q = self.c_search.text().strip().lower()
        for m in history.messages(sid):
            body = _md(m["text"]) if m["role"] == "ai" else html.escape(m["text"]).replace("\n", "<br>")
            if q and q in (m["text"] or "").lower():
                body = f"<span style='background:#3a3110'>{body}</span>"
            who = "You" if m["role"] == "user" else "SuperAI"
            parts.append(f"<div class='{'user' if m['role'] == 'user' else 'ai'}'><div class='who'>{who} • "
                         f"{_when(m['ts'])}</div>{body}</div>")
        self.c_view.setHtml("".join(parts) or "<i>(empty)</i>")

    def continue_chat(self):
        sid = self._sel(self.c_table)
        if not sid:
            return
        s = history.get_session(sid)
        if s and s["source"] == "phone":
            QMessageBox.information(self, "History", "This is a Telegram chat. It opens on the laptop as a copy - "
                                                     "new messages here are saved as a laptop chat.")
        if self.on_continue:
            self.on_continue(sid)
            self.load_chats()

    def rename_chat(self):
        sid = self._sel(self.c_table)
        if not sid:
            return
        s = history.get_session(sid)
        t, ok = QInputDialog.getText(self, "Rename chat", "New name:", text=s["title"])
        if ok and t.strip():
            history.rename(sid, t)
            self.load_chats(); self.show_chat()

    def pin_chat(self):
        sid = self._sel(self.c_table)
        if sid:
            history.pin(sid, not history.get_session(sid)["pinned"])
            self.load_chats()

    def export_chat(self):
        sid = self._sel(self.c_table)
        if not sid:
            return
        s = history.get_session(sid)
        safe = "".join(ch for ch in s["title"] if ch.isalnum() or ch in " -_")[:50].strip() or "chat"
        folder = os.path.join(ROOT, "data", "reports")
        os.makedirs(folder, exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(self, "Export chat", os.path.join(folder, safe + ".md"),
                                              "Markdown (*.md);;Text (*.txt)")
        if path:
            history.export_markdown(sid, path)
            self.info.setText(f"Saved: {path}")

    def delete_chat(self):
        sid = self._sel(self.c_table)
        if not sid:
            return
        if sid == self.current_session():
            QMessageBox.information(self, "History", "This chat is open now. Press 🆕 New chat first, then delete it.")
            return
        s = history.get_session(sid)
        if QMessageBox.question(self, "Delete chat", f"Delete this chat and its tasks for good?\n\n{s['title']}") \
                == QMessageBox.Yes:
            history.delete_session(sid)
            self.c_view.clear(); self.c_title.setText("<i>Deleted</i>")
            self.load_chats(); self.load_tasks()

    # ------------------------------------------------------------------ tasks
    def _tasks_tab(self):
        w = QWidget(); v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.t_search = QLineEdit(); self.t_search.setPlaceholderText("🔍 Search tasks (request, answer, tool names)…")
        self.t_search.returnPressed.connect(self.load_tasks)
        self.t_only = QCheckBox("Only tasks that used tools"); self.t_only.toggled.connect(self.load_tasks)
        b = QPushButton("Search"); b.clicked.connect(self.load_tasks)
        row.addWidget(self.t_search, 1); row.addWidget(self.t_only); row.addWidget(b)
        v.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.t_table = _table(["When", "Task", "From", "Tools used", "Time", "Status"])
        self.t_table.itemSelectionChanged.connect(self.show_task)
        split.addWidget(self.t_table)
        right = QWidget(); rv = QVBoxLayout(right); rv.setContentsMargins(0, 0, 0, 0)
        self.t_view = QTextBrowser(); self.t_view.setOpenExternalLinks(True)
        self.t_view.document().setDefaultStyleSheet(CSS)
        rv.addWidget(self.t_view, 1)
        btns = QHBoxLayout()
        for text, fn, obj in [("🔁 Run this task again", self.rerun_task, "primary"),
                              ("💬 Open its chat", self.open_task_chat, None), ("🗑 Delete task", self.delete_task, "stop")]:
            bt = QPushButton(text); bt.clicked.connect(fn)
            if obj:
                bt.setObjectName(obj)
            btns.addWidget(bt)
        rv.addLayout(btns)
        split.addWidget(right)
        split.setSizes([640, 610])
        v.addWidget(split, 1)
        return w

    def load_tasks(self):
        keep = self._sel(self.t_table)
        rows = history.list_tasks(self.t_search.text().strip(), self.t_only.isChecked())
        t = self.t_table
        t.blockSignals(True)
        t.setRowCount(0)
        for d in rows:
            r = t.rowCount(); t.insertRow(r)
            names = []
            for c in d["tools"]:
                if c["name"] not in names:
                    names.append(c["name"])
            req = " ".join((d["request"] or "").split())
            t.setItem(r, 0, _item(_when(d["ts"]), GREY))
            t.setItem(r, 1, _item(req[:110] + ("…" if len(req) > 110 else ""), None, d["id"]))
            t.setItem(r, 2, _item(SRC.get(d["source"], d["source"]), GREY))
            t.setItem(r, 3, _item(", ".join(names[:4]) + (f" +{len(names) - 4}" if len(names) > 4 else "") or "-"))
            t.setItem(r, 4, _item(f"{d['seconds']:.0f}s" if d["seconds"] else "", GREY))
            col = {"done": GREEN, "stopped": GOLD, "error": RED}.get(d["status"], GREY)
            t.setItem(r, 5, _item({"done": "✅ done", "stopped": "■ stopped", "error": "⚠ error"}
                                  .get(d["status"], d["status"]), col))
            if d["id"] == keep:
                t.selectRow(r)
        t.blockSignals(False)
        self._update_info()

    def show_task(self):
        tid = self._sel(self.t_table)
        d = history.get_task(tid) if tid else None
        if not d:
            return
        out = [f"<div class='who'>{_when(d['ts'])} • {SRC.get(d['source'], d['source'])} • {d['steps']} steps • "
               f"{d['seconds']:.0f}s • {d['status']}</div>",
               f"<div class='user'><div class='who'>Task</div>{html.escape(d['request'] or '').replace(chr(10), '<br>')}</div>"]
        if d["tools"]:
            out.append(f"<p><b style='color:{GOLD}'>What SuperAI did ({len(d['tools'])} tool calls):</b></p>")
            for i, c in enumerate(d["tools"], 1):
                res = html.escape(c.get("result", "")[:700])
                out.append(f"<div class='tool'><b>{i}. 🔧 {html.escape(c['name'])}</b> "
                           f"<code>{html.escape(c.get('args', '')[:300])}</code><br>"
                           f"<span style='color:{GREY}'>↳ {res}</span></div>")
        else:
            out.append(f"<p style='color:{GREY}'>(answered directly, no tools)</p>")
        out.append(f"<div class='ai'><div class='who'>Answer</div>{_md(d['answer'])}</div>")
        self.t_view.setHtml("".join(out))

    def rerun_task(self):
        tid = self._sel(self.t_table)
        d = history.get_task(tid) if tid else None
        if d and self.on_rerun:
            if QMessageBox.question(self, "Run again", "Run this task again in the main window now?\n\n"
                                    + (d["request"] or "")[:300]) == QMessageBox.Yes:
                self.on_rerun(d["request"])

    def open_task_chat(self):
        tid = self._sel(self.t_table)
        d = history.get_task(tid) if tid else None
        if not d:
            return
        self.tabs.setCurrentIndex(0)
        self.c_search.clear(); self.c_src.setCurrentIndex(0)
        self.load_chats()
        for r in range(self.c_table.rowCount()):
            if self.c_table.item(r, 1).data(Qt.UserRole) == d["session_id"]:
                self.c_table.selectRow(r)
                break

    def delete_task(self):
        tid = self._sel(self.t_table)
        if tid and QMessageBox.question(self, "Delete task", "Delete this task from the list?") == QMessageBox.Yes:
            history.delete_task(tid)
            self.t_view.clear()
            self.load_tasks()

    # ------------------------------------------------------------------ misc
    def _update_info(self):
        s = history.stats()
        self.info.setText(f"{s['chats']} chats • {s['messages']} messages • {s['tasks']} tasks  —  saved in "
                          f"data\\history.db (pressing 🆕 New chat never deletes anything)")

    def refresh(self):
        self.load_chats()
        self.load_tasks()

    def _auto_refresh(self):
        if self.isVisible() and not self.c_search.hasFocus() and not self.t_search.hasFocus():
            self.refresh()

    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)
