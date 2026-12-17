"""
🎓 SuperAI Learning Center - teaches ITIL 4, CCNA, AWS, Intune and German (A0->A2),
with AI lessons, multiple-choice quizzes, and LISTEN buttons (English / Urdu / German).
Progress is saved per subject.
"""
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QCheckBox,
                               QListWidget, QListWidgetItem, QTextBrowser, QSplitter, QLineEdit, QFrame,
                               QProgressBar, QMessageBox)

try:
    import markdown as _md
except Exception:
    _md = None

from tools import learn as L
from ui.speaker import Speaker

GREEN, RED, GOLD, GREY, TEXT, BG, PANEL = "#30a46c", "#e5484d", "#d4a017", "#9aa3b8", "#e6e6e6", "#0f1117", "#171a23"


def _html(text):
    if _md:
        try:
            return _md.markdown(text or "", extensions=["fenced_code", "tables"])
        except Exception:
            pass
    return "<pre style='white-space:pre-wrap;font-family:Segoe UI'>" + (text or "").replace("<", "&lt;") + "</pre>"


class LearnWindow(QWidget):
    def __init__(self, ask_ai=None):
        super().__init__()
        self.ask_ai = ask_ai
        self._timers = []
        self.qz = []
        self.qi = 0
        self.score = 0
        self.speaker = Speaker(self)
        self._cache = {}        # (subject, tid, lang) -> lesson text
        self.setWindowTitle("SuperAI Learning Center")
        self.resize(1200, 840)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            self.setStyleSheet(f"QWidget{{background:{BG};color:{TEXT};font-family:'Segoe UI'}}")

        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("<b style='color:%s;font-size:13pt'>🎓 Learning Center</b>" % GOLD))
        self.subject = QComboBox()
        for s in L.subjects():
            self.subject.addItem(L.SUBJECT_LABEL.get(s, s), s)
        self.subject.currentIndexChanged.connect(self._load_subject)
        self.german = QCheckBox("🇩🇪 quiz in German")
        top.addSpacing(16); top.addWidget(QLabel("Subject")); top.addWidget(self.subject)
        top.addWidget(self.german)
        top.addStretch(1)
        self.prog = QProgressBar(); self.prog.setFixedWidth(220)
        top.addWidget(self.prog)
        v.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        left = QWidget(); lv = QVBoxLayout(left)
        lv.addWidget(QLabel("Topics"))
        self.topics = QListWidget()
        self.topics.currentRowChanged.connect(self._select_topic)
        lv.addWidget(self.topics, 1)
        split.addWidget(left)

        right = QWidget(); rv = QVBoxLayout(right)
        self.title = QLabel(""); self.title.setStyleSheet(f"color:{GOLD};font-size:13pt;font-weight:bold")
        self.title.setWordWrap(True)
        rv.addWidget(self.title)

        btns = QHBoxLayout()
        self.b_teach = QPushButton("📖 Teach me this"); self.b_teach.setObjectName("primary")
        self.b_teach.clicked.connect(lambda: self._load_lesson("en", speak=False))
        self.b_quiz = QPushButton("📝 Quiz me (multiple choice)")
        self.b_quiz.clicked.connect(self._start_quiz)
        self.b_done = QPushButton("✓ Mark as learned")
        self.b_done.clicked.connect(self._mark_done)
        self.b_book = QPushButton("📄 Open my book (PDF)")
        self.b_book.clicked.connect(self._open_book); self.b_book.hide()
        btns.addWidget(self.b_teach); btns.addWidget(self.b_quiz); btns.addWidget(self.b_done); btns.addWidget(self.b_book); btns.addStretch(1)
        rv.addLayout(btns)

        # listen (text-to-speech) buttons
        lrow = QHBoxLayout()
        lrow.addWidget(QLabel("🔊 Listen & explain:"))
        self.b_en = QPushButton("🔊 English"); self.b_en.clicked.connect(lambda: self._load_lesson("en", speak=True))
        self.b_ur = QPushButton("🔊 اردو"); self.b_ur.clicked.connect(lambda: self._load_lesson("ur", speak=True))
        self.b_de = QPushButton("🔊 Deutsch"); self.b_de.clicked.connect(lambda: self._load_lesson("de", speak=True))
        self.b_stop = QPushButton("⏹ Stop"); self.b_stop.clicked.connect(self.speaker.stop)
        for b in (self.b_en, self.b_ur, self.b_de, self.b_stop):
            lrow.addWidget(b)
        lrow.addStretch(1)
        rv.addLayout(lrow)

        self.lesson = QTextBrowser(); self.lesson.setOpenExternalLinks(True)
        rv.addWidget(self.lesson, 3)

        # quiz panel
        self.qbox = QFrame(); self.qbox.setObjectName("card")
        qv = QVBoxLayout(self.qbox)
        self.q_label = QLabel(""); self.q_label.setWordWrap(True)
        self.q_label.setStyleSheet("font-size:12pt;font-weight:bold")
        qrow0 = QHBoxLayout()
        qrow0.addWidget(self.q_label, 1)
        self.b_q_en = QPushButton("🔊"); self.b_q_en.setFixedWidth(40)
        self.b_q_en.setToolTip("Read the question in English")
        self.b_q_en.clicked.connect(self._speak_question)
        qrow0.addWidget(self.b_q_en)
        qv.addLayout(qrow0)
        self.opt_btns = []
        for i in range(4):
            b = QPushButton(""); b.clicked.connect(lambda _=False, ix=i: self._answer(ix))
            b.setStyleSheet("text-align:left;padding:9px")
            self.opt_btns.append(b); qv.addWidget(b)
        self.q_explain = QLabel(""); self.q_explain.setWordWrap(True); self.q_explain.setTextFormat(Qt.RichText)
        qv.addWidget(self.q_explain)
        qr = QHBoxLayout()
        self.q_score = QLabel(""); self.q_score.setStyleSheet(f"color:{GREY}")
        self.b_next = QPushButton("Next →"); self.b_next.clicked.connect(self._next_q); self.b_next.setEnabled(False)
        qr.addWidget(self.q_score); qr.addStretch(1); qr.addWidget(self.b_next)
        qv.addLayout(qr)
        self.qbox.hide()
        rv.addWidget(self.qbox, 2)

        arow = QHBoxLayout()
        self.ask = QLineEdit(); self.ask.setPlaceholderText("Ask the tutor anything about this topic…")
        self.ask.returnPressed.connect(self._ask)
        ab = QPushButton("Ask"); ab.clicked.connect(self._ask)
        arow.addWidget(self.ask, 1); arow.addWidget(ab)
        rv.addLayout(arow)

        split.addWidget(right)
        split.setSizes([300, 900])
        v.addWidget(split, 1)

        self._load_subject()

    # ---- background helper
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
                tm.stop()
                done(out.get("r"))
        tm.timeout.connect(check); tm.start(200)
        self._timers.append(tm)

    def _subj(self):
        return self.subject.currentData()

    def _tid(self):
        it = self.topics.currentItem()
        return it.data(Qt.UserRole) if it else None

    # ---- subject / topics
    def _load_subject(self, *_):
        s = self._subj()
        self.b_book.setVisible(bool(L.book_path(s)))
        self.topics.clear()
        for t in L.topics(s):
            mark = "✓ " if t["done"] else "• "
            label = f"{mark}{t['id']}. {t['title']}" + (f"   ({t['score']})" if t["score"] else "")
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, t["id"])
            if t["done"]:
                it.setForeground(Qt.green)
            self.topics.addItem(it)
        d, tot = L.progress(s)
        self.prog.setMaximum(tot); self.prog.setValue(d)
        self.prog.setFormat(f"{d}/{tot} done")
        if self.topics.count():
            self.topics.setCurrentRow(0)

    def _select_topic(self, *_):
        self.speaker.stop()
        tid = self._tid()
        t = L._topic(self._subj(), tid) if tid else None
        self.qbox.hide()
        if t:
            self.title.setText(f"{t['title']}")
            self.lesson.setHtml(f"<p style='color:{GREY}'>Press <b>📖 Teach me this</b> for the lesson, "
                                f"or a 🔊 button to listen in English, Urdu or German.</p>"
                                f"<p style='color:{GREY}'>{t['notes']}</p>")

    # ---- lesson (teach + listen)
    def _load_lesson(self, lang, speak=False):
        tid = self._tid()
        if not tid:
            return
        s = self._subj()
        key = (s, tid, lang)
        if key in self._cache:
            self.lesson.setHtml(_html(self._cache[key]))
            if speak:
                self.speaker.say_lang(self._cache[key], lang)
            return
        name = {"en": "English", "ur": "Urdu", "de": "German"}.get(lang, lang)
        self.lesson.setHtml(f"<p style='color:{GOLD}'>Preparing the {name} lesson… (the AI is writing it, 5-20 s)</p>")

        def done(r):
            if isinstance(r, Exception):
                self.lesson.setHtml(f"<p style='color:{RED}'>{r}</p>")
                return
            self._cache[key] = r
            self.lesson.setHtml(_html(r))
            if speak:
                self.speaker.say_lang(r, lang)
        self._bg(lambda: L.teach(s, tid, lang), done)

    def _mark_done(self):
        tid = self._tid()
        if tid:
            L.mark(self._subj(), tid, "")
            self._refresh_keep()

    def _refresh_keep(self):
        row = self.topics.currentRow()
        self._load_subject()
        if 0 <= row < self.topics.count():
            self.topics.setCurrentRow(row)

    # ---- quiz
    def _start_quiz(self):
        tid = self._tid()
        if not tid:
            return
        self.qbox.show()
        self.q_label.setText("Making your questions… (5-20 s)")
        self.q_explain.setText(""); self.b_next.setEnabled(False)
        for b in self.opt_btns:
            b.hide()
        s, g = self._subj(), self.german.isChecked()
        self._bg(lambda: L.quiz(s, tid, 4, g), self._quiz_ready)

    def _quiz_ready(self, r):
        if isinstance(r, Exception) or not r:
            self.q_label.setText("Could not make a quiz. Is the AI engine running? (Brain box). Try again.")
            return
        self.qz = r; self.qi = 0; self.score = 0
        self._show_q()

    def _show_q(self):
        q = self.qz[self.qi]
        self.q_label.setText(f"Q{self.qi + 1}/{len(self.qz)}:  {q['q']}")
        self.q_explain.setText("")
        self.b_next.setEnabled(False)
        for i, b in enumerate(self.opt_btns):
            if i < len(q["options"]):
                b.setText(f"{chr(65 + i)}.  {q['options'][i]}")
                b.setEnabled(True); b.setStyleSheet("text-align:left;padding:9px"); b.show()
            else:
                b.hide()
        self.q_score.setText(f"Score: {self.score}/{self.qi}")

    def _speak_question(self):
        if self.qz and 0 <= self.qi < len(self.qz):
            q = self.qz[self.qi]
            txt = q["q"] + ". " + ". ".join(f"{chr(65 + i)}: {o}" for i, o in enumerate(q["options"]))
            lang = "de" if (self._subj() == "German" and self.german.isChecked()) else "en"
            self.speaker.say_lang(txt, lang)

    def _answer(self, ix):
        q = self.qz[self.qi]
        correct = q["correct"]
        for i, b in enumerate(self.opt_btns):
            b.setEnabled(False)
            if i == correct:
                b.setStyleSheet(f"text-align:left;padding:9px;background:{GREEN};color:#06240f;font-weight:bold")
            elif i == ix:
                b.setStyleSheet(f"text-align:left;padding:9px;background:{RED};color:#2a0b0b;font-weight:bold")
        if ix == correct:
            self.score += 1
            head = f"<b style='color:{GREEN}'>✓ Correct!</b>"
        else:
            head = f"<b style='color:{RED}'>✗ Not quite.</b>"
        self.q_explain.setText(f"{head}<br>{q.get('explain', '')}")
        self.q_score.setText(f"Score: {self.score}/{self.qi + 1}")
        self.b_next.setEnabled(True)
        if self.qi == len(self.qz) - 1:
            self.b_next.setText("Finish ✓")

    def _next_q(self):
        if self.qi < len(self.qz) - 1:
            self.qi += 1
            self.b_next.setText("Next →")
            self._show_q()
        else:
            total = len(self.qz)
            pct = int(self.score / total * 100) if total else 0
            L.mark(self._subj(), self._tid(), f"{self.score}/{total}")
            self.qbox.hide()
            msg = (f"Score: {self.score}/{total} ({pct}%). "
                   + ("Great - topic marked learned." if pct >= 75 else
                      "Good try - read the lesson again and re-quiz to lock it in."))
            QMessageBox.information(self, "Quiz finished", msg)
            self._refresh_keep()

    def _open_book(self):
        from PySide6.QtWidgets import QMenu
        s = self._subj()
        bs = L.books(s)
        if not bs:
            QMessageBox.information(self, "Book", "No PDF book is added for this subject yet.")
            return
        if len(bs) == 1:
            L.open_book(s, bs[0][1])
            return
        m = QMenu(self)
        for lbl, path in bs:
            act = m.addAction(lbl)
            act.triggered.connect(lambda _=False, pp=path: L.open_book(s, pp))
        m.exec(self.b_book.mapToGlobal(self.b_book.rect().bottomLeft()))

    # ---- ask tutor (opens main chat)
    def _ask(self):
        t = self.ask.text().strip()
        if not t:
            return
        tid = self._tid()
        top = L._topic(self._subj(), tid) if tid else None
        ctx = f" (about {self._subj()} - {top['title']})" if top else ""
        if self.ask_ai:
            self.ask_ai(f"As my patient tutor{ctx}, answer simply for a learner: {t}")
            self.ask.clear()
        else:
            QMessageBox.information(self, "Tutor", "Open SuperAI's main window to chat with the tutor.")

    def closeEvent(self, e):
        try:
            self.speaker.stop()
        except Exception:
            pass
        super().closeEvent(e)
