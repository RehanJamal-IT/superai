"""SuperAI desktop window (PySide6)."""
import html
import os
import threading
import time

import markdown as md
from PySide6.QtCore import Qt, QObject, QThread, Signal, Slot, QTimer
from PySide6.QtGui import QAction, QFont, QKeySequence, QShortcut, QTextCursor, QIcon
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTextBrowser, QPlainTextEdit,
                               QPushButton, QLabel, QComboBox, QSplitter, QFileDialog, QToolBar, QMessageBox,
                               QInputDialog, QApplication, QSizePolicy, QTabBar, QLineEdit)

from core.config import config, ROOT
from core.runtime import runtime
from core.permissions import permissions
from ui.dialogs import PermissionDialog, SettingsDialog, MemoryDialog

STYLE = """
* { font-family: 'Segoe UI', 'Segoe UI Variable', sans-serif; font-size: 10.5pt; }
QMainWindow, QDialog, QWidget { background: #0b0d12; color: #e8ebf2; }

QTextBrowser, QPlainTextEdit, QLineEdit, QListWidget, QTableWidget, QComboBox, QSpinBox, QDoubleSpinBox {
  background: #141824; border: 1px solid #262c3a; border-radius: 10px; padding: 8px; color: #e8ebf2;
  selection-background-color: #e0a93b; selection-color: #0b0d12; }
QTextBrowser:focus, QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus { border: 1px solid #e0a93b; }

QPushButton { background: #1b2130; border: 1px solid #2c3346; border-radius: 10px; padding: 8px 16px; color: #e8ebf2; }
QPushButton:hover { background: #242c3e; border: 1px solid #3a435c; }
QPushButton:pressed { background: #2c3550; }
QPushButton#primary {
  background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #f0c05a, stop:1 #d99a1f);
  color: #1a1203; font-weight: 700; border: none; border-radius: 10px; padding: 9px 20px; }
QPushButton#primary:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #ffd277, stop:1 #e8ad2e); }
QPushButton#stop {
  background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #e0564e, stop:1 #b3261e);
  color: #fff; border: none; font-weight: 700; }

QToolBar { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #11141d, stop:1 #0d1016);
  border: none; border-bottom: 1px solid #1d2230; spacing: 4px; padding: 6px 8px; }
QToolBar QToolButton { padding: 7px 11px; border-radius: 9px; color: #cfd6e6; }
QToolBar QToolButton:hover { background: #1f2636; color: #fff; }
QToolBar QToolButton:checked { background: #2a3245; color: #f0c05a; }

QTabWidget::pane { border: 1px solid #1d2230; border-radius: 10px; top: -1px; }
QTabBar::tab { background: transparent; color: #9aa3b8; padding: 9px 18px; margin-right: 4px;
  border: none; border-radius: 9px; }
QTabBar::tab:hover { background: #171c28; color: #e8ebf2; }
QTabBar::tab:selected { background: #1b2130; color: #f0c05a; border-bottom: 2px solid #e0a93b; }

QHeaderView::section { background: #161b27; padding: 6px; border: none; color: #9aa3b8; }
QTableWidget { gridline-color: #222838; alternate-background-color: #11151f; }

QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #141824; border: 1px solid #2c3346; selection-background-color: #e0a93b;
  selection-color: #0b0d12; border-radius: 8px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2c3346; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3a435c; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #2c3346; border-radius: 5px; min-width: 30px; }

QLabel#status { color: #8b93a7; padding: 2px 6px; }
QGroupBox { border: 1px solid #262c3a; border-radius: 10px; margin-top: 10px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #f0c05a; font-weight: 600; }
QCheckBox { spacing: 8px; }
/* top bar: brand + search, category tabs, tools row */
QToolBar#header { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #131826, stop:1 #0d1016);
  border: none; padding: 8px 12px; spacing: 8px; }
QToolBar#cats { background: #0d1016; border: none; border-bottom: 1px solid #1d2230; padding: 4px 12px; spacing: 6px; }
QToolBar#tools { background: #0b0d12; border: none; border-bottom: 1px solid #1d2230; padding: 8px 12px; spacing: 6px; }
QToolBar#tools QToolButton { background: #141824; border: 1px solid #232a3b; border-radius: 10px;
  padding: 7px 14px; color: #dfe5f1; margin-right: 2px; }
QToolBar#tools QToolButton:hover { background: #1f2636; border-color: #3a435c; color: #ffffff; }
QToolBar#tools QToolButton:pressed { background: #2c3550; }
QToolBar#header QToolButton { padding: 7px 12px; border-radius: 9px; color: #cfd6e6; }
QToolBar#header QToolButton:hover { background: #1f2636; color: #fff; }
QToolBar#header QToolButton:checked { background: #2a3245; color: #f0c05a; }
QLineEdit#search { background: #0f1320; border: 1px solid #262c3a; border-radius: 16px; padding: 7px 14px; }
QLineEdit#search:focus { border: 1px solid #e0a93b; }
QTabBar#cat_tabs::tab { background: transparent; color: #8b93a7; padding: 7px 16px; margin-right: 6px;
  border: none; border-radius: 10px; font-weight: 600; }
QTabBar#cat_tabs::tab:hover { background: #171c28; color: #e8ebf2; }
QTabBar#cat_tabs::tab:selected { background: #1f2636; color: #f0c05a; border-bottom: 2px solid #e0a93b; }
QToolTip { background: #141824; color: #e8ebf2; border: 1px solid #e0a93b; border-radius: 6px; padding: 5px; }
"""

CHAT_CSS = """
body { background:#0b0d12; color:#e8ebf2; font-family:'Segoe UI'; font-size:10.5pt; }
.user { background:#1e2d46; border:1px solid #2b456e; border-radius:14px; padding:10px 14px; margin:10px 0 10px 90px; }
.ai   { background:#141824; border:1px solid #262c3a; border-left:3px solid #e0a93b; border-radius:14px;
        padding:10px 14px; margin:10px 90px 10px 0; }
.who  { color:#f0c05a; font-weight:bold; font-size:9pt; letter-spacing:0.3px; margin-bottom:3px; }
.sys  { color:#8b93a7; font-style:italic; margin:8px 4px; font-size:9.5pt; }
pre   { background:#090b10; border:1px solid #222838; border-radius:10px; padding:10px; }
pre, code { color:#8fe3a2; font-family:'Cascadia Code','Consolas',monospace; font-size:10pt; }
code  { background:#090b10; border-radius:4px; padding:1px 4px; }
a { color:#6db3ff; text-decoration:none; }
table { border-collapse:collapse; margin:6px 0; }
td, th { border:1px solid #2a3040; padding:5px 9px; }
th { background:#161b27; color:#f0c05a; }
"""


class Bridge(QObject):
    """Lets the agent thread talk to the UI safely."""
    event = Signal(str, str)
    ask = Signal(str, str)
    hide = Signal()
    show = Signal()

    def __init__(self):
        super().__init__()
        self._answer = False

    def request_permission(self, category, summary):
        if QThread.currentThread() is QApplication.instance().thread():
            self.direct_ask(category, summary)   # already on UI thread
        else:
            self.ask.emit(category, summary)     # BlockingQueuedConnection -> waits for the dialog
        return self._answer


class AgentThread(QThread):
    done = Signal(str)

    def __init__(self, agent, text, attachments):
        super().__init__()
        self.agent, self.text, self.attachments = agent, text, attachments

    def run(self):
        try:
            self.done.emit(self.agent.run(self.text, self.attachments))
        except Exception as e:
            import traceback
            self.done.emit(f"**Error:** {e}\n\n```\n{traceback.format_exc()[-2000:]}\n```")



class VoiceThread(QThread):
    heard = Signal(str)
    failed = Signal(str)

    def run(self):
        try:
            from ui import voice
            self.heard.emit(voice.listen(max_sec=15) or "")
        except Exception as e:
            import traceback
            self.failed.emit(f"{type(e).__name__}: {e}")

class InputBox(QPlainTextEdit):
    send = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.send.emit()
            return
        super().keyPressEvent(e)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        from core.agent import Agent
        self.agent = Agent()
        self.worker = None
        self.messages = []           # (role, text)
        self.attachments = []

        self.setWindowTitle(f"{config['assistant_name']} — your local super AI")
        self.resize(1320, 860)
        icon = os.path.join(ROOT, "assets", "icon.ico")
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))
        self.setStyleSheet(STYLE)

        # bridge between agent thread and UI
        self.bridge = Bridge()
        self.bridge.event.connect(self.on_event)
        self.bridge.ask.connect(self.on_ask, Qt.BlockingQueuedConnection)
        self.bridge.direct_ask = self.on_ask
        self.bridge.hide.connect(self.showMinimized)
        self.bridge.show.connect(self._restore)
        runtime.on_event = lambda k, d: self.bridge.event.emit(k, str(d))
        runtime.hide_ui = self.bridge.hide.emit
        runtime.show_ui = self.bridge.show.emit
        permissions.ask_callback = self.bridge.request_permission

        self._build_toolbar()
        self._build_body()
        self._start_hotkey()
        QTimer.singleShot(300, self.check_brain)
        if config.get("market_watch", True):
            QTimer.singleShot(5000, self._start_market_watch)

    # ------------------------------------------------------------------ layout
    def _build_toolbar(self):
        """Top of the window: brand + search + Settings/Talk/Brain, then category tabs, then the tools of the
        chosen category. Typing in the search box lists matching tools from every category."""
        from PySide6.QtWidgets import QTabBar, QLineEdit
        groups = [
            ("💬 Chat", [
                ("🆕 New chat", self.new_chat, "Start a new chat (the old one is saved in History)"),
                ("🕘 History", self.open_history, "Open an earlier chat and continue it (Ctrl+H)"),
                ("☀ My day", lambda: self.quick("Use daily_digest() and give me my day in a short, clear "
                                                "overview: what needs my attention first."),
                 "Your day in one short overview"),
            ]),
            ("🧰 Work", [
                ("🤖 Agents", self.open_agents, "Background agents: add tasks, the scheduler runs them 24/7"),
                ("🎫 IT desk", self.open_it, "Helpdesk, board, inventory, Microsoft 365, scripts"),
                ("💼 Career", self.open_career, "Job search and applications"),
                ("🗂 Projects", self.open_projects, "Group chats, files and notes by project"),
                ("🧩 Artifacts", self.open_artifacts, "Pages, documents and tools SuperAI has made"),
                ("⭐ Prompts", self.open_prompts, "Saved prompts you use again and again"),
                ("🔌 Connectors", self.open_connectors, "Connect Outlook, Drive, Telegram and other apps"),
            ]),
            ("📈 Markets", [
                ("📈 Markets", self.open_markets, "Prices, trade plans and market news"),
                ("🎓 Forex School", lambda: self.quick(
                    "Use forex_lesson('next') and teach me that lesson step by step like a teacher, "
                    "with a live market example, then give me a 3-question quiz."), "Next forex lesson with a quiz"),
            ]),
            ("🎨 Creative", [
                ("🎨 Style", self.open_style, "Writing and design style presets"),
                ("🎬 Video Studio", self.open_video, "Make videos from text and images"),
                ("🐱 Story Short", self.open_short, "Short animated story videos"),
                ("✂ Quick Edit", self.open_edit, "Quick edits to text, images and video"),
                ("🌐 Websites", self.open_websites, "Build and manage websites"),
            ]),
            ("📚 Knowledge", [
                ("🧠 Memory", self.open_memory, "What SuperAI remembers about you"),
                ("📚 Learn topic", self.learn_topic, "Teach SuperAI a topic so it can use it later"),
                ("🎓 Learn", self.open_learn, "Study mode with lessons and quizzes"),
                ("🗂 Index folder", self.index_folder, "Make a folder of your files searchable"),
                ("🧠 Brain Lab", self.open_brainlab, "Test and compare the AI models"),
            ]),
            ("🖥 Computer", [
                ("🖥 Hardware", self.open_hardware, "Live CPU, memory, disk, GPU and temperatures"),
                ("⏺ Record screen", self.toggle_record, "Record the screen (press again to stop)"),
                ("🖥 System", lambda: self.quick("Show my system status with system_info."),
                 "System status report"),
            ]),
        ]
        self._cat_names = [c for c, _ in groups]
        self._cat_actions = {}
        self._all_actions = []
        for cat, items in groups:
            acts = []
            for text, fn, tip in items:
                a = QAction(text, self)
                a.setToolTip(tip)
                a.triggered.connect(fn)
                if text.startswith("⏺"):
                    self.rec_action = a
                acts.append(a)
            self._cat_actions[cat] = acts
            self._all_actions += acts

        # --- row 1: brand, search, Settings, Talk, Auto-read, Brain
        head = QToolBar("Header"); head.setObjectName("header"); head.setMovable(False)
        self.addToolBar(Qt.TopToolBarArea, head)
        head.addWidget(QLabel(f"  ⚡ <b style='color:#f0c05a;font-size:15pt'>{config['assistant_name']}</b>  "))
        self.tool_search = QLineEdit(); self.tool_search.setObjectName("search")
        self.tool_search.setPlaceholderText("🔍  Find a tool…  e.g. markets, video, job")
        self.tool_search.setClearButtonEnabled(True)
        self.tool_search.setMinimumWidth(320); self.tool_search.setMaximumWidth(460)
        self.tool_search.textChanged.connect(self._filter_tools)
        head.addWidget(self.tool_search)
        spacer = QWidget(); spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        head.addWidget(spacer)
        settings = QAction("⚙️ Settings", self); settings.setToolTip("Change SuperAI settings")
        settings.triggered.connect(self.open_settings)
        head.addAction(settings)
        self._all_actions.append(settings)
        talk = QAction("🎙 Talk", self); talk.setToolTip("Speak to SuperAI (it listens, then answers out loud)")
        talk.triggered.connect(self.talk)
        head.addAction(talk)
        auto = QAction("🔊 Auto-read", self); auto.setCheckable(True); auto.setChecked(config.get("auto_read", False))
        auto.setToolTip("Read every new answer aloud automatically (each answer also has its own 🔊 Play)")
        auto.toggled.connect(lambda on: (config.set("auto_read", on), (not on) and self.speaker.stop()))
        head.addAction(auto)
        head.addSeparator()
        head.addWidget(QLabel("Brain: "))
        self.mode_box = QComboBox(); self.mode_box.addItems(["local", "auto", "cloud"])
        self.mode_box.setCurrentText(config["mode"])
        self.mode_box.currentTextChanged.connect(lambda m: config.set("mode", m))
        head.addWidget(self.mode_box)
        self.model_box = QComboBox(); self.model_box.setEditable(True); self.model_box.setMinimumWidth(190)
        self.model_box.setCurrentText(config["local_model"])
        self.model_box.currentTextChanged.connect(lambda m: m and config.set("local_model", m))
        head.addWidget(self.model_box)

        # --- row 2: category tabs
        self.addToolBarBreak(Qt.TopToolBarArea)
        cats = QToolBar("Categories"); cats.setObjectName("cats"); cats.setMovable(False)
        self.cat_tabs = QTabBar(); self.cat_tabs.setObjectName("cat_tabs")
        self.cat_tabs.setExpanding(False); self.cat_tabs.setDrawBase(False)
        for name in self._cat_names:
            self.cat_tabs.addTab(name)
        self.cat_tabs.currentChanged.connect(self._show_category)
        cats.addWidget(self.cat_tabs)
        self.addToolBar(Qt.TopToolBarArea, cats)

        # --- row 3: tools of the chosen category
        self.addToolBarBreak(Qt.TopToolBarArea)
        self.tools_bar = QToolBar("Tools"); self.tools_bar.setObjectName("tools"); self.tools_bar.setMovable(False)
        self.addToolBar(Qt.TopToolBarArea, self.tools_bar)
        self._show_category(0)

    def _show_category(self, index):
        if self.tool_search.text().strip():
            return                                    # search results are showing; keep them
        cat = self._cat_names[max(0, index)]
        self.tools_bar.clear()
        for a in self._cat_actions[cat]:
            self.tools_bar.addAction(a)

    def _filter_tools(self, text):
        q = text.strip().lower()
        if not q:
            self._show_category(self.cat_tabs.currentIndex())
            return
        self.tools_bar.clear()
        hits = [a for a in self._all_actions
                if q in a.text().lower() or q in a.toolTip().lower()]
        for a in hits:
            self.tools_bar.addAction(a)
        if not hits:
            self.tools_bar.addWidget(QLabel(f"  No tool matches “{text.strip()}”"))

    def _build_body(self):
        central = QWidget(); self.setCentralWidget(central)
        v = QVBoxLayout(central)
        split = QSplitter(Qt.Horizontal)
        self.chat = QTextBrowser(); self.chat.setOpenLinks(False)
        self.chat.anchorClicked.connect(self._chat_link)          # links + 🔊 Play / Pause / Stop
        from ui.speaker import Speaker
        self.speaker = Speaker(self)
        self.speaker.changed.connect(lambda: self.render(keep_scroll=True))
        self.chat.document().setDefaultStyleSheet(CHAT_CSS)
        split.addWidget(self.chat)
        right = QWidget(); rv = QVBoxLayout(right); rv.setContentsMargins(0, 0, 0, 0)
        rv.addWidget(QLabel("<b>Live activity</b>"))
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setFont(QFont("Consolas", 9))
        self.log.setMaximumBlockCount(5000)
        rv.addWidget(self.log)
        split.addWidget(right)
        split.setSizes([900, 420])
        v.addWidget(split, 1)

        self.status = QLabel("Ready"); self.status.setObjectName("status"); v.addWidget(self.status)

        row = QHBoxLayout()
        self.input = InputBox(); self.input.setMaximumHeight(110)
        self.input.setPlaceholderText("Tell me what to do…  (Enter = send, Shift+Enter = new line, "
                                      "Ctrl+Alt+X = emergency stop)")
        self.input.send.connect(self.send)
        attach = QPushButton("📎"); attach.setToolTip("Attach files"); attach.clicked.connect(self.attach)
        self.send_btn = QPushButton("Send ➤"); self.send_btn.setObjectName("primary"); self.send_btn.clicked.connect(self.send)
        self.stop_btn = QPushButton("■ Stop"); self.stop_btn.setObjectName("stop"); self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        row.addWidget(attach); row.addWidget(self.input, 1)
        col = QVBoxLayout(); col.addWidget(self.send_btn); col.addWidget(self.stop_btn); row.addLayout(col)
        v.addLayout(row)
        QShortcut(QKeySequence("Esc"), self, activated=self.stop)
        QShortcut(QKeySequence("Ctrl+H"), self, activated=self.open_history)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_chat)
        self.add_msg("sys", f"Hi {config['user_name']}! I run on your laptop. I can work with your files, "
                            "the internet, your apps, mouse and keyboard — and I remember what I learn. "
                            "Installing apps always needs your OK.")
        try:
            from core import history
            history.import_old_conversations()
            last = history.last_session("desktop")
            if last:
                s = history.get_session(last)
                self.add_msg("sys", f"🕘 Your last chat: \"{s['title']}\" — open 🕘 History (Ctrl+H) to continue "
                                    "it or any older chat/task.")
        except Exception as e:
            self.add_msg("sys", f"(history not available: {e})")

    # ------------------------------------------------------------------ chat rendering
    def add_msg(self, role, text):
        self.messages.append((role, text))
        self.render()

    def render(self, keep_scroll=False):
        sb = self.chat.verticalScrollBar()
        pos = sb.value()
        parts = []
        sp = getattr(self, "speaker", None)
        for i, (role, text) in enumerate(self.messages):
            if role == "user":
                parts.append(f"<div class='user'><div class='who'>{html.escape(config['user_name'])}</div>"
                             f"{html.escape(text).replace(chr(10), '<br>')}</div>")
            elif role == "ai":
                body = md.markdown(text, extensions=["fenced_code", "tables", "nl2br"])
                if sp and sp.current == i and sp.state == "speaking":
                    ctl = f"<a href='tts:pause:{i}'>⏸ Pause</a> &nbsp; <a href='tts:stop:{i}'>⏹ Stop</a> &nbsp;<i>reading…</i>"
                elif sp and sp.current == i and sp.state == "paused":
                    ctl = f"<a href='tts:play:{i}'>▶ Resume</a> &nbsp; <a href='tts:stop:{i}'>⏹ Stop</a>"
                else:
                    ctl = f"<a href='tts:play:{i}'>🔊 Play</a>"
                parts.append(f"<div class='ai'><div class='who'>{html.escape(config['assistant_name'])} "
                             f"&nbsp;<span style='font-weight:normal'>{ctl}</span></div>{body}</div>")
            else:
                parts.append(f"<div class='sys'>{html.escape(text)}</div>")
        self.chat.setHtml("".join(parts))
        if keep_scroll:
            sb.setValue(pos)
        else:
            self.chat.moveCursor(QTextCursor.End)

    def _chat_link(self, url):
        s = url.toString()
        if not s.startswith("tts:"):
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(url)
            return
        _, action, idx = s.split(":")
        idx = int(idx)
        try:
            if action == "play" and 0 <= idx < len(self.messages):
                self.speaker.play(idx, self.messages[idx][1])
                if getattr(self.speaker, "no_urdu_voice", False):
                    self.status.setText("No Urdu voice in Windows - add it: Settings > Time & language > Speech > "
                                        "Add voices > Urdu")
            elif action == "pause":
                self.speaker.pause()
            else:
                self.speaker.stop()
        except Exception as e:
            self.status.setText(f"Read aloud not available: {e}")

    # ------------------------------------------------------------------ actions
    def send(self):
        text = self.input.toPlainText().strip()
        if not text or self.worker:
            return
        self.input.clear()
        self.add_msg("user", text + (f"\n📎 {', '.join(os.path.basename(a) for a in self.attachments)}"
                                     if self.attachments else ""))
        self.run_agent(text)

    def quick(self, text):
        if self.worker:
            return
        self.add_msg("user", text)
        self.run_agent(text)

    def run_agent(self, text):
        self.worker = AgentThread(self.agent, text, list(self.attachments))
        self.attachments = []
        self.worker.done.connect(self.on_done)
        self.send_btn.setEnabled(False); self.stop_btn.setEnabled(True)
        self.log.appendPlainText(f"\n===== {time.strftime('%H:%M:%S')} {text[:120]}")
        self.worker.start()

    @Slot(str)
    def on_done(self, answer):
        self._last_answer = answer
        self.add_msg("ai", answer)
        if config.get("auto_read", False):          # 🔊 Auto-read new answers (toolbar switch)
            try:
                self.speaker.play(len(self.messages) - 1, answer)
            except Exception:
                pass
        self.worker = None
        self.send_btn.setEnabled(True); self.stop_btn.setEnabled(False)
        self.status.setText("Ready")
        self._restore()

    def stop(self):
        runtime.stop_event.set()
        self.status.setText("Stopping…")

    def new_chat(self):
        if self.worker:
            return
        try:
            self.speaker.stop()
        except Exception:
            pass
        had = self.agent.session_id
        self.agent.reset()
        self.messages = []
        self.add_msg("sys", "New chat started." + (" The previous chat is saved — open 🕘 History (Ctrl+H) to see "
                                                   "or continue it." if had else "") + " (Long-term memory is kept.)")

    def open_history(self):
        try:
            from ui.history_window import HistoryWindow
            if getattr(self, "_hist_win", None) is None:
                self._hist_win = HistoryWindow(on_continue=self.continue_session, on_rerun=self.quick,
                                               current_session=lambda: self.agent.session_id)
            self._hist_win.show(); self._hist_win.raise_(); self._hist_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"History window error: {e}")

    def continue_session(self, session_id):
        """Load an old chat from History into this window and keep talking in it."""
        if self.worker:
            self.add_msg("sys", "Wait until the current task is finished, then continue the old chat.")
            return
        from core import history
        s = history.get_session(session_id)
        msgs = self.agent.load_session(session_id)
        if s and s["source"] != "desktop":      # phone / old chats: continue as a new laptop chat with the same context
            self.agent.session_id = history.new_session("(continued) " + s["title"], "desktop")
            for m in msgs:
                history.add_message(self.agent.session_id, m["role"], m["text"])
        self.messages = []
        self.add_msg("sys", f"🕘 Continuing: {s['title'] if s else session_id}  "
                            f"({len(msgs)} messages loaded — I remember this conversation)")
        for m in msgs[-60:]:
            self.messages.append(("user" if m["role"] == "user" else "ai", m["text"]))
        if len(msgs) > 60:
            self.messages.insert(1, ("sys", f"… {len(msgs) - 60} older messages are in 🕘 History"))
        self.render()
        self._restore()

    def attach(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Attach files")
        if files:
            self.attachments += [f.replace("/", "\\") for f in files]
            self.status.setText("Attached: " + ", ".join(os.path.basename(f) for f in self.attachments))

    def open_settings(self):
        from core.llm import local_brain
        dlg = SettingsDialog(local_brain().list_models(), self)
        if dlg.exec():
            self.mode_box.setCurrentText(config["mode"])
            self.model_box.setCurrentText(config["local_model"])
            self.add_msg("sys", "Settings saved.")

    def talk(self):
        from ui import voice
        if not voice.available():
            self.status.setText("🎙 Voice not installed yet - run Install_Voice.bat in your SuperAI folder.")
            self.add_msg("sys", "To talk by voice, run **Install_Voice.bat** in D:\\SuperAI once (installs the "
                                "offline speech model). Then press 🎙 Talk again.")
            return
        if getattr(self, "worker", None) or getattr(self, "_voice", None):
            return
        self.status.setText("🎙 Listening… speak now")
        self._voice = VoiceThread()
        self._voice.heard.connect(self._on_heard)
        self._voice.failed.connect(self._on_voice_error)
        self._voice.start()

    @Slot(str)
    def _on_voice_error(self, msg):
        self._voice = None
        self.status.setText("🎙 Voice error")
        self.add_msg("sys", "🎙 Voice error: " + msg + "\n\nRun Test_Voice.bat in D:\\SuperAI and send me what it prints.")

    @Slot(str)
    def _on_heard(self, text):
        self._voice = None
        text = (text or "").strip()
        if not text:
            self.status.setText("🎙 Didn't catch that - press 🎙 Talk and speak again.")
            return
        config.set("auto_read", True)        # speak the answer back
        self.status.setText("Heard: " + text[:60])
        self.input.setPlainText(text)
        self.send()

    def open_style(self):
        from ui.extras import StyleDialog
        StyleDialog(self).exec()

    def open_prompts(self):
        from ui.extras import PromptsDialog
        PromptsDialog(self).exec()

    def open_projects(self):
        from ui.extras import ProjectsDialog
        ProjectsDialog(self).exec()
        self.update_project_label()

    def open_artifacts(self):
        from ui.extras import ArtifactsDialog
        ArtifactsDialog(self).exec()

    def open_connectors(self):
        from ui.extras import ConnectorsDialog
        ConnectorsDialog(self).exec()

    def update_project_label(self):
        try:
            name = config.get("active_project") or ""
            self.status.setText(("🗂 Project: " + name) if name else "Ready")
        except Exception:
            pass

    def open_agents(self):
        try:
            from ui.agents_window import AgentsWindow
            if getattr(self, "_agents_win", None) is None:
                self._agents_win = AgentsWindow()
            self._agents_win.show(); self._agents_win.raise_(); self._agents_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"Agents window error: {e}")

    def open_brainlab(self):
        try:
            from ui.brain_window import BrainWindow
            if getattr(self, "_brain_win", None) is None:
                self._brain_win = BrainWindow()
            self._brain_win.show(); self._brain_win.raise_(); self._brain_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"Brain Lab error: {e}")

    def open_edit(self):
        try:
            from ui.edit_window import EditWindow
            if getattr(self, "_edit_win", None) is None:
                self._edit_win = EditWindow()
            self._edit_win.show(); self._edit_win.raise_(); self._edit_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"Quick Edit error: {e}")

    def open_short(self):
        try:
            from ui.short_window import ShortWindow
            if getattr(self, "_short_win", None) is None:
                self._short_win = ShortWindow()
            self._short_win.show(); self._short_win.raise_(); self._short_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"Story Short error: {e}")

    def open_video(self):
        try:
            from ui.video_window import VideoWindow
            if getattr(self, "_vid_win", None) is None:
                self._vid_win = VideoWindow()
            self._vid_win.show(); self._vid_win.raise_(); self._vid_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"Video Studio error: {e}")

    def open_hardware(self):
        try:
            from ui.hardware_window import HardwareWindow
            if getattr(self, "_hw_win", None) is None:
                self._hw_win = HardwareWindow()
            self._hw_win.show(); self._hw_win.raise_(); self._hw_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"Hardware monitor error: {e}")

    def open_learn(self):
        try:
            from ui.learn_window import LearnWindow
            if getattr(self, "_learn_win", None) is None:
                self._learn_win = LearnWindow(ask_ai=self.quick)
            self._learn_win.show(); self._learn_win.raise_(); self._learn_win.activateWindow()
        except Exception as e:
            self.add_msg("sys", f"Learning window error: {e}")

    def open_websites(self):
        try:
            from ui.web_projects import WebProjectsWindow
            if getattr(self, "_web_win", None) is None:
                self._web_win = WebProjectsWindow(main=self)
            self._web_win.fill(keep=True)
            self._web_win.show(); self._web_win.raise_()
        except Exception as e:
            self.add_msg("sys", f"Websites window error: {e}")

    def open_markets(self):
        try:
            from ui.market_window import MarketWindow
            if getattr(self, "_market_win", None) is None:
                self._market_win = MarketWindow(ask_ai=self.quick)
            self._market_win.show(); self._market_win.raise_()
        except Exception as e:
            self.add_msg("sys", f"Markets window error: {e} - run update.bat once to install the new packages.")

    def open_it(self):
        try:
            from ui.it_window import ITWindow
            if getattr(self, "_it_win", None) is None:
                self._it_win = ITWindow(ask_ai=self.quick)
                self._it_win._mainwin = self
                try:
                    self._it_win._vendors_tab._mainwin = self
                except Exception:
                    pass
            self._it_win.show(); self._it_win.raise_()
        except Exception as e:
            self.add_msg("sys", f"IT window error: {e}")

    def open_career(self):
        try:
            from ui.career_window import CareerWindow
            if getattr(self, "_career_win", None) is None:
                self._career_win = CareerWindow(ask_ai=self.quick)
                self._career_win._mainwin = self
            self._career_win.show(); self._career_win.raise_()
        except Exception as e:
            self.add_msg("sys", f"Career window error: {e}")

    def open_memory(self):
        MemoryDialog(self).exec()

    def learn_topic(self):
        t, ok = QInputDialog.getText(self, "Learn", "What should I study and remember?")
        if ok and t:
            self.quick(f"Use research_and_learn to study this topic deeply and save it to memory: {t}")

    def index_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Folder to index (search inside all files)")
        if d:
            self.quick(f"Use index_folder on {d.replace('/', chr(92))} then tell me what you indexed.")

    def toggle_record(self):
        from tools.computer import recorder
        if recorder.thread:
            path = recorder.end()
            self.rec_action.setText("⏺ Record screen")
            self.add_msg("sys", f"Recording saved: {path}")
        else:
            path = recorder.start()
            self.rec_action.setText("⏹ Stop recording")
            self.add_msg("sys", f"Recording… ({path})")

    # ------------------------------------------------------------------ bridge slots
    @Slot(str, str)
    def on_event(self, kind, data):
        if kind in ("market", "alert"):
            self.log.appendPlainText(data)
            if kind == "alert" or data.startswith("⚠️"):
                self.add_msg("sys", data)
            return
        if kind == "progress":                    # live progress bar: update the status line only, log just the first and last
            self.status.setText(data[:200])
            if "] 1%" in data or "] 100%" in data or data.rstrip().endswith("100%") or "Done" in data:
                self.log.appendPlainText("🎵 " + data.lstrip("🎵 "))
            return
        prefix = {"status": "• ", "tool": "🔧 ", "result": "   ↳ ", "thought": "💭 ", "error": "⚠️ ", "answer": "✅ "}
        if kind == "answer":
            return
        if kind == "status":
            self.status.setText(data[:160])
        self.log.appendPlainText(prefix.get(kind, "") + data)

    @Slot(str, str)
    def on_ask(self, category, summary):
        was_min = self.isMinimized()
        dlg = PermissionDialog(category, summary, None)
        dlg.raise_(); dlg.activateWindow()
        dlg.exec()
        self.bridge._answer = dlg.answer
        verdict = {True: "ALLOWED once", "session": "ALLOWED this session", "always": "ALWAYS allowed",
                   "never": "BLOCKED forever", False: "DENIED"}.get(dlg.answer, str(dlg.answer))
        self.log.appendPlainText(f"🔐 {category}: {verdict}")
        if was_min:
            self.showMinimized()

    def _restore(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_(); self.activateWindow()

    # ------------------------------------------------------------------ misc
    def _start_market_watch(self):
        try:
            from tools import market
            market.start_watcher()
            self.log.appendPlainText("📈 Market news collector running (every 5 min) + price alerts + outlook accuracy")
            from tools import daily
            daily.start()
            from tools import telegram_bridge
            telegram_bridge.start()
            from tools import ticket_inbox
            ticket_inbox.start()
            from tools import monitor
            monitor.start()
            try:
                from tools import inventory
                for line in inventory.import_pending():
                    self.log.appendPlainText("📥 " + line)
            except Exception as e:
                self.log.appendPlainText(f"(inventory import: {e})")
            from tools import cloud_backup
            cloud_backup.start()
            from tools import itdesk_sync
            itdesk_sync.start()
            self.log.appendPlainText("🔁 Shared IT desk: synced with Google Drive every minute (Windows + Mac)")
            from tools import agents
            agents.start()
            self.log.appendPlainText("🤖 Agents (24/7) scheduler running - add tasks in the 🤖 Agents window")
            if config.get("autotrade_enabled"):
                from tools import autotrade
                autotrade.start_loop()
                self.log.appendPlainText("🤖 Auto-Trade running in the background (every scan is written to logs\\autotrade.log)")
            try:
                from tools import pulse
                if pulse.S("enabled"):
                    pulse.start()
                    self.log.appendPlainText("📡 Pulse engine running (virtual trades; see Markets > 📡 Pulse EA, log: logs\\pulse.log)")
            except Exception as e:
                self.log.appendPlainText(f"(Pulse engine not started: {e})")
            if config.get("helpdesk_auto_scan"):
                self.log.appendPlainText("🎫 Ticket inbox: collecting [IT-TICKET] e-mails every 2 min + AI advice")
            self.log.appendPlainText("📱 Telegram two-way: SuperAI answers your phone messages (only your chat)")
            self.log.appendPlainText("⏰ Daily scheduler running (jobs, ticket reminders, weekly journal)")
        except Exception as e:
            self.log.appendPlainText(f"(market collector not started: {e})")
        self._brief_timer = QTimer(self)
        self._brief_timer.timeout.connect(self._brief_tick)
        self._brief_timer.start(60_000)
        self._itdesk_timer = QTimer(self)
        self._itdesk_timer.timeout.connect(self._itdesk_tick)
        self._itdesk_timer.start(90_000)
        QTimer.singleShot(20_000, lambda: self._itdesk_tick(first=True))

    def _itdesk_tick(self, first=False):
        """Shared IT desk: at start (and when another computer started a new IT desk) ask 'use old data / start new'."""
        try:
            from tools import itdesk_sync as S
            from ui.itdesk_sync_ui import ask_workspace
            if not S.signed_in() or not (first or S.state["need"]):
                return
            if not first and time.time() - getattr(self, "_itdesk_asked", 0) < 3600:
                return
            self._itdesk_asked = time.time()
            ask_workspace(self, quiet=True)
        except Exception as e:
            self.log.appendPlainText(f"(shared IT desk: {e})")

    def _brief_tick(self):
        """Morning market brief once per weekday at config 'market_brief_time' (default 08:30, "" = off)."""
        at = config.get("market_brief_time", "08:30")
        today = time.strftime("%Y-%m-%d")
        if (not at or time.localtime().tm_wday >= 5 or time.strftime("%H:%M") < at
                or config.get("market_brief_last") == today or self.worker):
            return
        config.set("market_brief_last", today)
        self.quick("Good morning! Use daily_digest(send_to_phone=True) and economic_calendar(16), then give me my "
                   "MORNING BRIEF, short and clear: 1) meetings today, 2) important unread emails, 3) helpdesk - what "
                   "needs attention first, 4) markets: per symbol the trade-plan verdict, levels and your prediction "
                   "with %, key news with Dubai times, best hours to watch, 5) career: new good jobs and follow-ups.")

    def _start_hotkey(self):
        try:
            from pynput import keyboard
            self._hk = keyboard.GlobalHotKeys({"<ctrl>+<alt>+x": lambda: runtime.stop_event.set()})
            self._hk.daemon = True
            self._hk.start()
        except Exception as e:
            self.log.appendPlainText(f"(global stop hotkey unavailable: {e})")

    def check_brain(self):
        from core.llm import local_brain
        b = local_brain()
        models = b.list_models()
        if not models:
            self.add_msg("sys", "⚠️ Local brain (Ollama) is not running or has no models. Run install.bat once, "
                                "or start Ollama. Cloud mode still works if you add an API key in Settings.")
            return
        self.model_box.blockSignals(True)
        self.model_box.clear(); self.model_box.addItems(models)
        self.model_box.setCurrentText(config["local_model"])
        self.model_box.blockSignals(False)
        missing = [m for m in (config["local_model"], config["local_vision_model"], config["embed_model"])
                   if not any(x == m or x.split(":")[0] == m for x in models)]
        if missing:
            self.add_msg("sys", f"⚠️ Models not downloaded yet: {', '.join(missing)} — run install.bat.")
        else:
            self.status.setText(f"Brain ready: {config['local_model']} • eyes: {config['local_vision_model']}")

    def closeEvent(self, e):
        runtime.stop_event.set()
        try:
            from tools import cloud_backup
            self.status.setText("Saving to Google Drive…")
            QApplication.processEvents()
            cloud_backup.on_close()
        except Exception:
            pass
        try:
            from tools import itdesk_sync
            itdesk_sync.on_close()
        except Exception:
            pass
        try:
            from tools import market
            if market.watcher:
                market.watcher.stop.set()
        except Exception:
            pass
        try:
            from core import engine
            engine.stop()
        except Exception:
            pass
        try:
            from tools.computer import recorder
            recorder.end()
        except Exception:
            pass
        super().closeEvent(e)
