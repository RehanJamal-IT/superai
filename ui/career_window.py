"""Career window: 🔎 Jobs  ·  📋 Applications  ·  👤 Profile & CV  ·  🎤 Interview practice."""
import datetime as dt
import os
import time

from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget, QComboBox,
                               QLineEdit, QTextBrowser, QSplitter, QMessageBox, QFileDialog, QPlainTextEdit,
                               QCheckBox, QSpinBox, QInputDialog)

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT, PANEL
from ui.it_window import _bg

COUNTRIES = ["Germany", "Malta", "UK", "Ireland", "Netherlands", "Europe"]


class CareerWindow(QWidget):
    def __init__(self, ask_ai=None):
        super().__init__()
        from tools import jobs
        self.J = jobs
        self.ask_ai = ask_ai
        self._timers = []
        self.setWindowTitle("SuperAI - Career (Europe job hunt)")
        self.resize(1300, 820)
        self.setStyleSheet(f"QTableWidget{{background:{PANEL};alternate-background-color:#1c2030;color:{TEXT};"
                           f"gridline-color:#2a2f3d}} QHeaderView::section{{background:#20242f;color:{GREY};"
                           f"border:0;padding:4px}}")
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)
        self._build_jobs()
        self._build_apps()
        self._build_profile()
        self._build_interview()
        self.refresh_jobs()
        self.refresh_apps()

    def _ai(self, p):
        if not self.ask_ai:
            return
        mw = getattr(self, "_mainwin", None)
        if mw is not None and getattr(mw, "worker", None):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(self, "SuperAI busy",
                                   "SuperAI is still working on the previous task. Please wait for it to finish.")
            return
        self.ask_ai(p)
        if mw is not None:                         # show the chat so you can see the answer
            try:
                mw.show(); mw.raise_(); mw.activateWindow()
            except Exception:
                pass

    # ---------------------------------------------------------------- jobs
    def _build_jobs(self):
        from core.config import config
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.country_boxes = {}
        chosen = config.get("career_countries") or ["Germany", "Malta", "UK", "Europe"]
        for c in COUNTRIES:
            cb = QCheckBox(c)
            cb.setChecked(c in chosen)
            self.country_boxes[c] = cb
            row.addWidget(cb)
        self.kw = QLineEdit(", ".join(self.J.roles()))
        self.kw.setToolTip("Job titles to search, comma separated")
        row.addWidget(self.kw, 1)
        go = QPushButton("🔎 Search now")
        go.clicked.connect(self.search)
        row.addWidget(go)
        v.addLayout(row)
        row = QHBoxLayout()
        self.min_score = QSpinBox()
        self.min_score.setRange(0, 100)
        self.min_score.setValue(55)
        self.min_score.valueChanged.connect(lambda _: self.refresh_jobs())
        self.j_status = QComboBox()
        self.j_status.addItems(["", "new", "saved", "applied", "hidden"])
        self.j_status.currentIndexChanged.connect(lambda _: self.refresh_jobs())
        self.j_info = QLabel("")
        for wd in (QLabel("Min match %"), self.min_score, QLabel("Status"), self.j_status, self.j_info):
            row.addWidget(wd)
        row.addStretch(1)
        v.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.j_table = _table(["Match", "Title", "Company", "Location", "Source", "Found", "Status", "id"])
        self.j_table.itemSelectionChanged.connect(self.show_job)
        self.j_table.cellDoubleClicked.connect(lambda r, c: self.open_job())
        split.addWidget(self.j_table)
        right = QWidget()
        rv = QVBoxLayout(right)
        self.j_view = QTextBrowser()
        self.j_view.setOpenExternalLinks(True)
        rv.addWidget(self.j_view, 1)
        r = QHBoxLayout()
        for text, fn in (("🌐 Open", self.open_job),
                         ("✍ Tailored CV + cover letter", lambda: self._job_ai(
                             "Use job_view('{id}'). Write a TAILORED CV and COVER LETTER for this job using ONLY true "
                             "facts from my profile and CV (never invent degrees, certificates or experience). Match "
                             "their keywords honestly, put the most relevant achievements first, English, 2 pages "
                             "max CV, cover letter under 300 words. Save both with job_documents('{id}', ...).")),
                         ("🎯 Should I apply?", lambda: self._job_ai(
                             "Use job_view('{id}') and tell me honestly: how well do I fit (strong points, gaps like "
                             "German language or degree), visa/relocation chances, and should I apply?")),
                         ("🛂 Visa + net pay fit", lambda: self._job_ai(
                             "Use relocation_fit('{id}'). Then answer its 4 points, using WEB SEARCH for the current "
                             "2026 visa salary thresholds. Be honest and concise; compare net pay to my tax-free Dubai package.")),
                         ("🚀 Apply for me", self.apply_job),
                         ("📂 Open job + my docs", self.open_and_prepare),
                         ("⭐ Save", lambda: self._set_status("saved")), ("✅ Applied", self.mark_applied),
                         ("🙈 Hide", lambda: self._set_status("hidden"))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r.addWidget(b)
        rv.addLayout(r)
        split.addWidget(right)
        split.setSizes([780, 520])
        v.addWidget(split, 1)
        self.tabs.addTab(w, "🔎 Jobs")

    def _sel_job(self):
        r = self.j_table.currentRow()
        it = self.j_table.item(r, 7) if r >= 0 else None
        return it.text() if it else None

    def _job_ai(self, prompt):
        jid = self._sel_job()
        if not jid:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Select a job", "Click a job in the list first, then press the button.")
            return
        self._ai(prompt.replace("{id}", jid))

    def apply_job(self):
        from PySide6.QtWidgets import QMessageBox
        from core.config import config
        jid = self._sel_job()
        if not jid:
            QMessageBox.information(self, "Select a job", "Click a job in the list first, then press Apply.")
            return
        # applying through a web form works far better with the cloud brain
        if (config.get("mode") or "") == "local":
            r = QMessageBox.question(self, "Use cloud brain for applying?",
                "Filling a web application form works much better with the cloud brain.\n\n"
                "Switch Brain to 'auto' for this? (recommended)",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                return
            if r == QMessageBox.Yes:
                config.set("mode", "auto")
                mw = getattr(self, "_mainwin", None)
                if mw is not None and hasattr(mw, "mode_box"):
                    try:
                        mw.mode_box.setCurrentText("auto")
                    except Exception:
                        pass
        prompt = (
            "APPLY for job '{id}' now. Do the FULL task - do NOT stop after making the documents.\n"
            "1) job_view('{id}') to read the job, my profile and my CV, and get the job URL.\n"
            "2) job_documents('{id}', ...) to save a tailored CV + cover letter (ONLY true facts, never invent a "
            "degree or certificate).\n"
            "3) Open that exact job URL in Chrome (use_connector('Google Chrome') then go to the URL, or open_app the "
            "URL). Then read_screen and find the Apply button / form.\n"
            "4) Fill the form step by step from my profile: name, email, phone, location; upload the saved CV .docx "
            "file; paste the cover letter. read_screen after each step to check what happened.\n"
            "5) If a login, captcha, or a question you are unsure about appears, STOP and ask me.\n"
            "6) When the form is filled, STOP before the final Submit, show me a short summary of what you entered, and "
            "ask my permission before submitting.\n"
            "IMPORTANT: creating the documents is NOT the end - you MUST continue and actually open the browser and "
            "fill the form.")
        self._job_ai(prompt)

    def open_and_prepare(self):
        import os
        import webbrowser
        from PySide6.QtWidgets import QMessageBox
        from core.config import ROOT
        jid = self._sel_job()
        if not jid:
            QMessageBox.information(self, "Select a job", "Click a job in the list first.")
            return
        j = self.J.job(jid) or {}
        url = (j.get("url") or "").strip()
        if url.startswith("http"):
            webbrowser.open(url)
        # open the applications folder (where tailored CV + cover letters are saved)
        apps_dir = os.path.join(ROOT, "data", "applications")
        os.makedirs(apps_dir, exist_ok=True)
        try:
            os.startfile(apps_dir)
        except Exception:
            pass
        QMessageBox.information(self, "Ready to apply",
            "I opened:\n"
            "  • the job page in your browser\n"
            "  • your applications folder (tailored CV + cover letter)\n\n"
            "On the page: click Apply, upload the CV .docx, and paste the cover letter.\n"
            "Tip: press '✍ Tailored CV + cover letter' first if you haven't made them for this job.")

    def search(self):
        from core.config import config
        cs = [c for c, cb in self.country_boxes.items() if cb.isChecked()]
        ks = [k.strip() for k in self.kw.text().split(",") if k.strip()]
        config.set("career_countries", cs)
        config.set("career_roles", ks)
        self.j_info.setText("searching… (1-3 minutes)")

        def done(r):
            if isinstance(r, Exception):
                self.j_info.setText(f"⚠ {r}")
            else:
                new, total = r
                self.j_info.setText(f"{total} postings checked, {len(new)} new")
            self.refresh_jobs()
        self._timers.append(_bg(lambda: self.J.run_search(cs, ks), done))

    def refresh_jobs(self):
        rows = self.J.jobs(self.min_score.value(), self.j_status.currentText(), 60)
        t = self.j_table
        t.setRowCount(len(rows))
        for i, j in enumerate(rows):
            col = GREEN if j["score"] >= 75 else GOLD if j["score"] >= 60 else GREY
            t.setItem(i, 0, _item(f"{j['score']}%", col, True))
            t.setItem(i, 1, _item(j["title"]))
            t.setItem(i, 2, _item(j["company"] or "-"))
            t.setItem(i, 3, _item(j["location"] or j["country"]))
            t.setItem(i, 4, _item(j["source"], GREY))
            t.setItem(i, 5, _item(dt.datetime.fromtimestamp(j["found"]).strftime("%d %b")))
            t.setItem(i, 6, _item(j["status"], GREEN if j["status"] == "applied" else None))
            t.setItem(i, 7, _item(j["id"], GREY))

    def show_job(self):
        j = self.J.job(self._sel_job() or "")
        if not j:
            return
        esc = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;")
        self.j_view.setHtml(f"<h3>{esc(j['title'])}</h3><p><b>{esc(j['company'])}</b> · {esc(j['location'])} · "
                            f"{esc(j['source'])} · posted {esc(j['posted'])}</p><p>Match <b>{j['score']}%</b> - "
                            f"{esc(j['reasons'])}</p><p><a href='{j['url']}'>{esc(j['url'])}</a></p>"
                            f"<p>{esc(j['description'][:3000])}</p>")

    def open_job(self):
        j = self.J.job(self._sel_job() or "")
        if j:
            QDesktopServices.openUrl(QUrl(j["url"]))

    def _set_status(self, st):
        jid = self._sel_job()
        if jid:
            self.J.set_status(jid, st)
            self.refresh_jobs()

    def mark_applied(self):
        jid = self._sel_job()
        if jid:
            self.J.add_application(jid, status="Applied")
            self.refresh_jobs()
            self.refresh_apps()

    # ---------------------------------------------------------------- applications
    def _build_apps(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.a_sum = QLabel("")
        v.addWidget(self.a_sum)
        self.a_table = _table(["#", "Status", "Title", "Company", "Applied", "Next step", "Follow up", "Notes", "CV"])
        self.a_table.cellDoubleClicked.connect(self._open_app_docs)
        v.addWidget(self.a_table, 1)
        r = QHBoxLayout()
        self.a_status = QComboBox()
        self.a_status.addItems(self.J.APP_STATUSES)
        self.a_next = QLineEdit()
        self.a_next.setPlaceholderText("next step, e.g. 'HR call Tue 10:00'")
        self.a_note = QLineEdit()
        self.a_note.setPlaceholderText("notes")
        upd = QPushButton("Update selected")
        upd.clicked.connect(self.update_app)
        add = QPushButton("➕ Add manually")
        add.clicked.connect(self.add_app)
        fu = QPushButton("✉ Follow-up email")
        fu.clicked.connect(lambda: self._app_ai("Write a short, polite follow-up email for my application #{id} "
                                                "(use job_applications to see it). Open it as an Outlook draft only."))
        for wd in (self.a_status, self.a_next, self.a_note, upd, add, fu):
            r.addWidget(wd)
        v.addLayout(r)
        self.tabs.addTab(w, "📋 Applications")

    def _sel_app(self):
        r = self.a_table.currentRow()
        it = self.a_table.item(r, 0) if r >= 0 else None
        return int(it.text()) if it else None

    def _app_ai(self, p):
        aid = self._sel_app()
        if aid:
            self._ai(p.replace("{id}", str(aid)))

    def refresh_apps(self):
        apps = self.J.applications()
        due = {a["id"] for a in self.J.follow_ups_due()}
        t = self.a_table
        t.setRowCount(len(apps))
        by = {}
        for i, a in enumerate(apps):
            by[a["status"]] = by.get(a["status"], 0) + 1
            col = GREEN if a["status"] in ("Interview", "Second interview", "Offer") else RED if a["status"] == "Rejected" else None
            t.setItem(i, 0, _item(a["id"]))
            t.setItem(i, 1, _item(a["status"], col, True))
            t.setItem(i, 2, _item(a["title"]))
            t.setItem(i, 3, _item(a["company"]))
            t.setItem(i, 4, _item(dt.datetime.fromtimestamp(a["applied"]).strftime("%d %b") if a["applied"] else "-"))
            t.setItem(i, 5, _item(a["next_step"] or ""))
            t.setItem(i, 6, _item("FOLLOW UP NOW" if a["id"] in due else
                                  (dt.datetime.fromtimestamp(a["follow_up"]).strftime("%d %b") if a["follow_up"] else ""),
                                  RED if a["id"] in due else GREY))
            t.setItem(i, 7, _item(a["notes"] or ""))
            t.setItem(i, 8, _item("📄 open" if a["cv_path"] else "", GOLD))
        self.a_sum.setText("  ".join(f"{k}: {v}" for k, v in by.items()) or "No applications yet.")

    def _open_app_docs(self, r, c):
        aid = self._sel_app()
        a = next((x for x in self.J.applications() if x["id"] == aid), None)
        if a and a["cv_path"]:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(a["cv_path"])))

    def update_app(self):
        aid = self._sel_app()
        if aid:
            self.J.update_application(aid, status=self.a_status.currentText(), next_step=self.a_next.text().strip(),
                                      notes=self.a_note.text().strip())
            self.a_next.clear()
            self.a_note.clear()
            self.refresh_apps()

    def add_app(self):
        title, ok = QInputDialog.getText(self, "Application", "Job title:")
        if not ok or not title.strip():
            return
        comp, ok = QInputDialog.getText(self, "Application", "Company:")
        self.J.add_application("", title.strip(), comp.strip() if ok else "", "", "", "Applied")
        self.refresh_apps()

    # ---------------------------------------------------------------- profile
    def _build_profile(self):
        from core.config import config
        w = QWidget()
        v = QVBoxLayout(w)
        r = QHBoxLayout()
        self.cv_path = QLineEdit(config.get("cv_path", ""))
        pick = QPushButton("Choose my CV (Word / PDF)…")
        pick.clicked.connect(self.pick_cv)
        r.addWidget(QLabel("CV file"))
        r.addWidget(self.cv_path, 1)
        r.addWidget(pick)
        v.addLayout(r)
        v.addWidget(QLabel("My profile (SuperAI uses ONLY these true facts for scoring and for tailored CVs):"))
        self.profile = QPlainTextEdit(self.J.profile())
        v.addWidget(self.profile, 1)
        r = QHBoxLayout()
        save = QPushButton("💾 Save profile")
        save.clicked.connect(self.save_profile)
        imp = QPushButton("🧠 Improve my CV")
        imp.clicked.connect(lambda: self._ai("Read my CV (job_view needs a job, so use read_file on my CV path from "
                                             "the Career profile) and give me concrete improvements for European IT "
                                             "Manager / SysAdmin jobs: structure, achievements with numbers, keywords "
                                             "(M365, Intune, AD...), what to remove. Only true facts."))
        r.addWidget(save)
        r.addWidget(imp)
        r.addStretch(1)
        v.addLayout(r)
        self.tabs.addTab(w, "👤 Profile & CV")

    def pick_cv(self):
        p, _ = QFileDialog.getOpenFileName(self, "My CV", os.path.expanduser("~/Documents"), "CV (*.docx *.pdf *.txt)")
        if p:
            self.cv_path.setText(p.replace("/", "\\"))
            self.save_profile()

    def save_profile(self):
        from core.config import config
        config.set("cv_path", self.cv_path.text().strip())
        config.set("career_profile", self.profile.toPlainText().strip())
        QMessageBox.information(self, "Profile", "Saved.")

    # ---------------------------------------------------------------- interview
    def _build_interview(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("Practice in the SuperAI chat: one question at a time, you answer, SuperAI scores you and "
                           "shows a better answer (STAR method). Tip: press Win+H in the chat box to speak your answer "
                           "(Windows voice typing)."))
        for text, kind in (("🖥 Technical (M365, Intune, AD, network)", "technical"),
                           ("🤝 HR (why Europe, salary, strengths)", "hr"),
                           ("👔 IT Manager (team, budget, incidents)", "manager"), ("🎲 Mixed", "mixed")):
            b = QPushButton(text)
            b.setMinimumHeight(44)
            b.clicked.connect(lambda _=False, k=kind: self._ai(
                f"Use interview_practice(kind='{k}'{', job_id=' + repr(self._sel_job()) if self._sel_job() else ''}) "
                f"and start my interview practice now. Ask the FIRST question only and wait for my answer."))
            v.addWidget(b)
        v.addStretch(1)
        self.tabs.addTab(w, "🎤 Interview practice")
