"""
IT window: 🎫 Helpdesk  ·  📜 Scripts  ·  ☁ Microsoft 365 / Intune  ·  🔗 Connections (Telegram, M365, phone sync,
trading balance, morning brief).
"""
import datetime as dt
import os
import threading
import time
import webbrowser

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QColor
from PySide6.QtWidgets import (QListWidget, QListWidgetItem, QAbstractItemView, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget, QComboBox,
                               QLineEdit, QTextBrowser, QSplitter, QDialog, QFormLayout, QDialogButtonBox,
                               QTextEdit, QMessageBox, QInputDialog, QFileDialog, QPlainTextEdit, QGroupBox,
                               QCheckBox, QSpinBox, QTabBar)

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT, BG, PANEL

PRIO_COL = {"Critical": RED, "High": "#f08c00", "Normal": TEXT, "Low": GREY}
# helpdesk filter tabs: (status filter used by the database, label)
FILTER_TABS = [("open", "Open"), ("overdue", "Overdue"), ("New", "New"), ("In progress", "In progress"),
               ("Waiting for user", "Waiting"), ("Resolved", "Resolved"), ("Closed", "Closed"), ("all", "All")]
STATUS_COL = {"New": "#4c8bf5", "Open": GOLD, "In progress": "#a78bfa", "Waiting for user": "#f08c00",
              "Resolved": GREEN, "Closed": GREY}


def _bg(fn, done):
    """Run fn() in a thread; done(result_or_exception) is called on the UI thread via a QTimer poll."""
    box = {}

    def work():
        try:
            box["r"] = fn()
        except Exception as e:
            box["r"] = e
    threading.Thread(target=work, daemon=True).start()
    t = QTimer()

    def check():
        if "r" in box:
            t.stop()
            done(box["r"])
    t.timeout.connect(check)
    t.start(300)
    return t


class NewTicketDialog(QDialog):
    def __init__(self, parent=None, t=None):
        super().__init__(parent)
        from tools import helpdesk as H
        self.setWindowTitle("Ticket" if t else "New ticket")
        self.resize(560, 460)
        f = QFormLayout(self)
        self.subject, self.requester, self.email, self.device, self.assigned = (QLineEdit() for _ in range(5))
        self.details = QTextEdit()
        self.priority = QComboBox()
        self.priority.addItems(["(auto)"] + H.PRIORITIES)
        self.category = QComboBox()
        self.category.addItems(["(auto)"] + list(H.CATEGORIES) + ["Other"])
        for lab, w in (("Subject *", self.subject), ("Requester", self.requester), ("Email", self.email),
                       ("Computer / asset", self.device), ("Priority", self.priority), ("Category", self.category),
                       ("Assigned to", self.assigned), ("Details", self.details)):
            f.addRow(lab, w)
        try:                                           # Claude fix 2026-10-20: suggest real technician names
            from PySide6.QtWidgets import QCompleter
            self.assigned.setCompleter(QCompleter([x["name"] for x in H.technicians() if x.get("name")]))
            self.assigned.setPlaceholderText("technician name (from IT desk > Connections)")
        except Exception:
            pass
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        p = self.priority.currentText()
        c = self.category.currentText()
        return dict(subject=self.subject.text().strip(), details=self.details.toPlainText().strip(),
                    requester=self.requester.text().strip(), email=self.email.text().strip(),
                    device=self.device.text().strip(), assigned=self.assigned.text().strip(),
                    priority="" if p.startswith("(") else p, category="" if c.startswith("(") else c)


class EmployeeAppDialog(QDialog):
    """Settings for the employees' 'IT Help' phone app + how to give it to everyone."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from core.config import config, ROOT
        self.root = ROOT
        self.setWindowTitle("📱 Employee IT Help app")
        self.resize(720, 620)
        v = QVBoxLayout(self)
        g = QGroupBox("Settings (built into the app)")
        f = QFormLayout(g)
        self.email = QLineEdit(config.get("helpdesk_inbox_email") or config.get("helpdesk_own_email") or "")
        self.email.setPlaceholderText("your Outlook address, e.g. rehan@metac...")
        self.company = QLineEdit(config.get("helpdesk_company") or "METAC")
        self.team = QLineEdit(config.get("helpdesk_team_name") or "METAC IT Support")
        self.phone = QLineEdit(config.get("helpdesk_it_phone") or "")
        self.phone.setPlaceholderText("optional - shown in the app for emergencies")
        self.domains = QLineEdit(config.get("helpdesk_domains") or "")
        self.domains.setPlaceholderText("company e-mail domains for the automatic reply, e.g. metac.ae (empty = mine)")
        f.addRow("Tickets go to (e-mail) *", self.email)
        f.addRow("Company name", self.company)
        f.addRow("Team name (signature)", self.team)
        f.addRow("IT phone (optional)", self.phone)
        f.addRow("Company domains", self.domains)
        v.addWidget(g)
        info = QTextBrowser()
        info.setOpenExternalLinks(True)
        info.setHtml(
            "<h3>How it works</h3><ol>"
            "<li>Press <b>Save</b>, then <b>Open build folder</b> and double-click <b>build_ithelp.bat</b> "
            "(same as the SuperAI phone app). It makes <b>METAC_IT_Help.apk</b>.</li>"
            "<li>Give the APK to employees: WhatsApp / e-mail / a shared folder link, or push it with "
            "<b>Intune</b> (Apps &gt; Android &gt; Line-of-business app) to the enrolled phones.</li>"
            "<li>Employee opens the app once, types name / department / phone, then for each problem: chooses the "
            "type, writes the problem, adds photos (camera or gallery) and presses <b>Send</b> - their phone's "
            "mail app sends it to you with subject <b>[IT-TICKET]</b>.</li>"
            "<li>Here: switch on <b>Auto-collect</b>. Every 2 minutes SuperAI makes the ticket, saves the photos, "
            "sends the short 'Ticket #… received' reply, and writes the 🧠 advice (cause + fix steps).</li></ol>"
            "<p><b>iPhone / PC users</b> (no app): send a normal e-mail to you with <b>[IT-TICKET]</b> at the start of "
            "the subject - it becomes a ticket the same way. Users can reply to the 'received' e-mail to add info.</p>"
            "<p style='color:#9aa3b8'>Everything is free: no server, no cloud account. Nothing leaves your Outlook "
            "and this laptop. SuperAI only reads e-mails with [IT-TICKET] or [Ticket #] in the subject.</p>")
        v.addWidget(info, 1)
        r = QHBoxLayout()
        save = QPushButton("💾 Save")
        save.clicked.connect(self.save)
        op = QPushButton("📂 Open build folder")
        op.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(
            os.path.join(self.root, "SuperAI_Android"))))
        cl = QPushButton("Close")
        cl.clicked.connect(self.accept)
        r.addWidget(save); r.addWidget(op); r.addStretch(1); r.addWidget(cl)
        v.addLayout(r)

    def save(self):
        from core.config import config
        em = self.email.text().strip()
        if "@" not in em:
            QMessageBox.warning(self, "IT Help app", "Please type the e-mail address where tickets should go.")
            return
        for k, w in (("helpdesk_inbox_email", self.email), ("helpdesk_company", self.company),
                     ("helpdesk_team_name", self.team), ("helpdesk_it_phone", self.phone),
                     ("helpdesk_domains", self.domains)):
            config.set(k, w.text().strip())
        path = os.path.join(self.root, "SuperAI_Android", "ithelp.properties")
        esc = lambda x: x.replace("\\", "").replace("\n", " ").strip()
        keep = []                                  # other settings (recipients=..., cc_email=...) stay
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                keep = [ln.rstrip("\n") for ln in fh if ln.split("=")[0].strip() not in
                        ("it_email", "company", "team", "it_phone") and "=" in ln]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"it_email={esc(em)}\ncompany={esc(self.company.text())}\n"
                     f"team={esc(self.team.text())}\nit_phone={esc(self.phone.text())}\n" + "".join(k + "\n" for k in keep))
        QMessageBox.information(self, "IT Help app", f"Saved. Now build the app with build_ithelp.bat\n({path})")


class TicketBoard(QListWidget):
    """One column of the board; drop a ticket here to change its status."""
    def __init__(self, status, on_drop):
        super().__init__()
        self.status, self.on_drop = status, on_drop
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setWordWrap(True)
        self.setSpacing(3)

    def dropEvent(self, e):
        src = e.source()
        if isinstance(src, TicketBoard) and src is not self:
            for it in src.selectedItems():
                self.on_drop(it.data(Qt.UserRole), self.status)
        e.ignore()


class ITWindow(QWidget):
    def __init__(self, ask_ai=None):
        super().__init__()
        from tools import helpdesk, scripts, m365
        self.H, self.S, self.X = helpdesk, scripts, m365
        self.ask_ai = ask_ai
        self.setWindowTitle("SuperAI - IT Manager desk")
        self.resize(1350, 860)
        self.setStyleSheet(f"QTableWidget{{background:{PANEL};alternate-background-color:#1c2030;color:{TEXT};"
                           f"gridline-color:#2a2f3d}} QHeaderView::section{{background:#20242f;color:{GREY};"
                           f"border:0;padding:4px}}")
        self._timers = []
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)
        self._build_helpdesk()
        self._build_board()
        from ui.it_tabs import InventoryTab, SoftwareTab, ChecklistTab, MonitorTab
        self.inv_tab = InventoryTab(ask_ai, self._run)
        self.tabs.addTab(self.inv_tab, "💻 Inventory")
        self.sw_tab = SoftwareTab(ask_ai, self._run)
        self.tabs.addTab(self.sw_tab, "📀 Software")
        self.tabs.addTab(ChecklistTab(), "✅ Joiners / Leavers")
        self.mon_tab = MonitorTab(self._run)
        self.tabs.addTab(self.mon_tab, "📡 Monitor")
        from ui.remote_support import RemoteSupportTab
        self.tabs.addTab(RemoteSupportTab(self._run), "🖥 Remote Support")
        from ui.inbox_window import InboxTab
        self.tabs.addTab(InboxTab(self._run), "📧 Email Assistant")
        from ui.vendors_tab import VendorsTab
        self._vendors_tab = VendorsTab(ask_ai=self.ask_ai, run_bg=self._run)
        self.tabs.addTab(self._vendors_tab, "🏢 Company Profiles")
        from ui.contracts_tab import ContractsTab
        self.tabs.addTab(ContractsTab(ask_ai=self.ask_ai, run_bg=self._run), "📑 Contracts")
        self._build_scripts()
        self._build_m365()
        self._build_connections()
        self.refresh_tickets()
        self.refresh_scripts()
        t = QTimer(self)
        t.timeout.connect(self.refresh_tickets)
        t.start(60000)

    def _run(self, fn, done):
        self._timers.append(_bg(fn, done))

    # ================================================================ HELPDESK
    def _build_helpdesk(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        for text, fn in (("➕ New ticket", self.new_ticket), ("📥 Import from Outlook", self.import_outlook),
                         ("📊 Monthly report", self.make_report), ("🧠 Summary", lambda: self._ai(
                             "Use helpdesk_summary and ticket_list('overdue') and tell me what needs my attention "
                             "today, which technician should take what, and any pattern (same problem many times)."))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        b = QPushButton("📬 Check inbox now")
        b.setToolTip("Collect [IT-TICKET] e-mails from the IT Help app + replies to tickets")
        b.clicked.connect(self.check_inbox)
        row.addWidget(b)
        b = QPushButton("📱 Employee app")
        b.clicked.connect(self.employee_app)
        row.addWidget(b)
        row.addStretch(1)
        self.t_search = QLineEdit()
        self.t_search.setPlaceholderText("🔍  search ticket, person, text…")
        self.t_search.setClearButtonEnabled(True)
        self.t_search.setMinimumWidth(280)
        self.t_search.returnPressed.connect(self.refresh_tickets)
        self.t_search.textChanged.connect(lambda _: self.refresh_tickets() if not self.t_search.text() else None)
        row.addWidget(self.t_search)
        v.addLayout(row)
        # headline numbers (cards)
        kpi = QHBoxLayout()
        kpi.setSpacing(10)
        self.t_kpi = {}
        for key, title in (("open", "Open now"), ("overdue", "Overdue"), ("closed", "Solved (30 days)"),
                           ("sla", "Solved within SLA"), ("avg", "Average time to solve")):
            card = QLabel()
            card.setTextFormat(Qt.RichText)
            card.setAlignment(Qt.AlignCenter)
            card.setMinimumHeight(70)
            self.t_kpi[key] = (card, title)
            kpi.addWidget(card, 1)
        v.addLayout(kpi)
        # status tabs with counts - Resolved is its own tab
        self.t_tabs = QTabBar()
        self.t_tabs.setExpanding(False)
        self.t_tabs.setDrawBase(False)
        self.t_tabs.setStyleSheet(
            f"QTabBar::tab {{ padding: 6px 14px; margin-right: 4px; border-radius: 6px; color: {GREY}; "
            f"background: {PANEL}; }}"
            f"QTabBar::tab:selected {{ color: #ffffff; background: #2f6fed; font-weight: 600; }}"
            f"QTabBar::tab:hover:!selected {{ color: {TEXT}; }}")
        for _key, label in FILTER_TABS:
            self.t_tabs.addTab(label)
        self.t_tabs.currentChanged.connect(lambda _: self.refresh_tickets())
        v.addWidget(self.t_tabs)
        v.addSpacing(4)
        self.t_stats = QLabel("")
        self.t_stats.setTextFormat(Qt.RichText)
        self.t_stats.setStyleSheet(f"color:{GREY}; font-size:12px")
        v.addWidget(self.t_stats)
        from core.config import config
        row = QHBoxLayout()
        self.t_auto = QCheckBox("Auto-collect tickets from my Outlook every 2 min (only [IT-TICKET] / [Ticket #] e-mails)")
        self.t_auto.setChecked(config.get("helpdesk_auto_scan", False))
        self.t_auto.toggled.connect(lambda on: (config.set("helpdesk_auto_scan", on), self._inbox_state()))
        self.t_ack = QCheckBox("Auto 'Ticket #… received' reply (company e-mails only)")
        self.t_ack.setChecked(config.get("helpdesk_auto_ack", True))
        self.t_ack.toggled.connect(lambda on: config.set("helpdesk_auto_ack", on))
        self.t_inbox = QLabel("")
        self.t_inbox.setStyleSheet(f"color:{GREY}")
        row.addWidget(self.t_auto); row.addWidget(self.t_ack); row.addStretch(1); row.addWidget(self.t_inbox)
        v.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.t_table = _table(["#", "Created", "Requester", "Subject", "Category", "Priority", "Status", "Due",
                               "Assigned"])
        self.t_table.itemSelectionChanged.connect(self.show_ticket)
        split.addWidget(self.t_table)
        right = QWidget()
        rv = QVBoxLayout(right)
        self.t_view = QTextBrowser()
        self.t_view.setOpenLinks(False)
        self.t_view.anchorClicked.connect(lambda u: QDesktopServices.openUrl(u))
        rv.addWidget(self.t_view, 1)
        r1 = QHBoxLayout()
        self.t_new_status = QComboBox()
        self.t_new_status.addItems(self.H.STATUSES)
        self.t_new_prio = QComboBox()
        self.t_new_prio.addItems(self.H.PRIORITIES)
        self.t_assign = QLineEdit()
        self.t_assign.setPlaceholderText("assign to (technician)")
        try:
            from PySide6.QtWidgets import QCompleter
            from core.config import config as _cfg
            self.t_assign.setCompleter(QCompleter([x["name"] for x in _cfg.get("technicians") or []]))
        except Exception:
            pass
        save = QPushButton("Save")
        save.clicked.connect(self.save_ticket)
        for wd in (self.t_new_status, self.t_new_prio, self.t_assign, save):
            r1.addWidget(wd)
        rv.addLayout(r1)
        self.t_note = QLineEdit()
        self.t_note.setPlaceholderText("add a note and press Enter")
        self.t_note.returnPressed.connect(self.add_note)
        rv.addWidget(self.t_note)
        r2 = QHBoxLayout()
        for text, fn in (("✅ Close with solution", self.close_ticket),
                         ("🧠 AI advice", self.write_advice),
                         ("📍 Name this place", self.name_place),
                         ("✉ Tell user: fixed", self.tell_user_fixed),
                         ("💬 Ask SuperAI", lambda: self._ai_ticket(
                             "Use ticket_view({id}). Give me clear numbered steps to fix it (first quick checks, then "
                             "deeper), using similar solved tickets if there are any. Simple words.")),
                         ("✉ Draft reply", lambda: self._ai_ticket(
                             "Use ticket_view({id}) and write a short, polite reply email to the user (what we are "
                             "doing / what they should try). Then use outlook_send to open it as a DRAFT only.")),
                         ("📜 Script for this", lambda: self._ai_ticket(
                             "Use ticket_view({id}). If a PowerShell script would help (check or fix), write it, "
                             "explain it simply, script_save it and script_check it. Do not run it."))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r2.addWidget(b)
        rv.addLayout(r2)
        split.addWidget(right)
        split.setSizes([800, 550])
        v.addWidget(split, 1)
        self.tabs.addTab(w, "🎫 Helpdesk")

    def _ai(self, prompt):
        if self.ask_ai:
            self.ask_ai(prompt)

    def _sel_id(self):
        r = self.t_table.currentRow()
        it = self.t_table.item(r, 0) if r >= 0 else None
        return int(it.text()) if it else None

    def _ai_ticket(self, prompt):
        tid = self._sel_id()
        if tid:
            self._ai(prompt.replace("{id}", str(tid)))

    def _filter(self):
        return FILTER_TABS[max(0, self.t_tabs.currentIndex())][0]

    def _card(self, key, value, color=None):
        card, title = self.t_kpi[key]
        c = color or TEXT
        card.setText(f"<div style='font-size:22px;font-weight:600;color:{c}'>{value}</div>"
                     f"<div style='font-size:12px;color:{GREY}'>{title}</div>")
        card.setStyleSheet(f"background:{PANEL}; border:1px solid #262b38; border-radius:8px; padding:6px;")

    def refresh_tickets(self):
        try:
            rows = self.H.search(self._filter(), self.t_search.text().strip())
            st = self.H.stats()
            cnt = self.H.counts()
        except Exception as e:
            self.t_stats.setText(f"<span style='color:{RED}'>{e}</span>")
            return
        # tab labels show how many tickets are behind each filter
        self.t_tabs.blockSignals(True)
        for i, (key, label) in enumerate(FILTER_TABS):
            n = cnt.get(key, 0)
            self.t_tabs.setTabText(i, f"{label}  ({n})" if n else label)
        self.t_tabs.blockSignals(False)
        # headline cards
        self._card("open", st["open_now"], GOLD if st["open_now"] else GREEN)
        self._card("overdue", st["overdue_now"], RED if st["overdue_now"] else GREEN)
        self._card("closed", st["closed"])
        sla_v = st["sla_pct"]
        sla_c = None if sla_v is None else (GREEN if sla_v >= 90 else GOLD if sla_v >= 75 else RED)
        self._card("sla", f"{sla_v:.0f}%" if sla_v is not None else "-", sla_c)
        self._card("avg", f"{st['avg_hours']:.1f} h" if st["avg_hours"] is not None else "-")
        sel = self._sel_id()
        t = self.t_table
        t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            overdue = r["status"] not in self.H.DONE and r["due"] < time.time()
            done = r["status"] in self.H.DONE
            col = RED if overdue else (GREY if done else None)
            t.setItem(i, 0, _item(r["id"], col))
            t.setItem(i, 1, _item(dt.datetime.fromtimestamp(r["created"]).strftime("%d %b %H:%M"), col))
            t.setItem(i, 2, _item(r["requester"] or "-", col))
            t.setItem(i, 3, _item(r["subject"], col))
            t.setItem(i, 4, _item(r["category"], col))
            t.setItem(i, 5, _item(r["priority"], PRIO_COL.get(r["priority"]), r["priority"] in ("Critical", "High")))
            t.setItem(i, 6, _item(("✔ " if r["status"] == "Resolved" else "") + r["status"],
                                  STATUS_COL.get(r["status"], col), bold=True))
            t.setItem(i, 7, _item(self.H._due_txt(r), RED if overdue else col, overdue))
            t.setItem(i, 8, _item(r["assigned"] or "", col))
            if sel and r["id"] == sel:
                t.selectRow(i)
        avg = f"{st['avg_hours']:.1f} h" if st["avg_hours"] is not None else "-"
        if hasattr(self, "t_inbox"):
            self._inbox_state()
        self.t_stats.setText(f"Showing <b>{len(rows)}</b> ticket(s) &nbsp;·&nbsp; last 30 days: {st['total']} created, "
                             f"{st['closed']} solved, average {avg}")

    def show_ticket(self):
        tid = self._sel_id()
        if not tid:
            return
        t = self.H.get(tid)
        if not t:
            return
        self.t_new_status.setCurrentText(t["status"])
        self.t_new_prio.setCurrentText(t["priority"])
        self.t_assign.setText(t["assigned"] or "")
        ns = self.H.notes(tid)
        sim = self.H.similar(tid)
        esc = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
        h = [f"<h3>#{t['id']} {esc(t['subject'])}</h3>",
             f"<p><b style='color:{PRIO_COL.get(t['priority'], TEXT)}'>{t['priority']}</b> · {t['category']} · "
             f"{t['status']} · due {dt.datetime.fromtimestamp(t['due']):%d %b %H:%M} ({self.H._due_txt(t)})</p>",
             f"<p>From: {esc(t['requester'])} {esc(t['email'])}" + (f" · device {esc(t['device'])}" if t["device"] else "")
             + (f" · 📞 {esc(t.get('phone'))}" if t.get("phone") else "")
             + (f" · 🏢 {esc(t.get('location'))}" if t.get("location") else "")
             + (f" · {esc(t['dept'])}" if t.get("dept") else "") + f" · via {t['source']}</p>",
             f"<p>{esc(t['details'])[:4000]}</p>"]
        if t.get("gps"):
            from tools import geo
            g = geo.parse(t["gps"])
            if g:
                h.insert(3, f"<p style='background:#1d2a1d;padding:6px'>📍 <b>Sent from: {esc(t.get('place') or '?')}"
                            f"</b> &nbsp; <a href='{geo.map_url(g[0], g[1])}'>open map</a> &nbsp; "
                            f"<small style='color:{GREY}'>{esc(t['gps'])}</small></p>")
        from tools import ticket_inbox as TI
        pics = TI.files_of(t)
        if pics:
            cells = []
            for pth in pics:
                url = QUrl.fromLocalFile(pth).toString()
                if pth.lower().endswith(TI.IMG_EXT) and not pth.lower().endswith(".heic"):
                    cells.append(f"<a href='{url}'><img src='{url}' width='230'></a>")
                else:
                    cells.append(f"<a href='{url}'>📎 {esc(os.path.basename(pth))}</a>")
            h.append("<h4>📷 From the user (click to open)</h4><p>" + " &nbsp; ".join(cells) + "</p>")
        if t.get("parent"):
            h.insert(1, f"<p style='color:{RED}'>🔗 Part of outage ticket #{t['parent']}</p>")
        kids = TI.linked(t["id"])
        if kids:
            h.insert(1, f"<p style='color:{RED}'><b>🔴 OUTAGE - {len(kids) + 1} users</b>: " +
                     ", ".join(f"#{k['id']} {esc(k['requester'] or '')}" for k in kids) +
                     " (closing this ticket closes them too)</p>")
        if t.get("csat"):
            h.insert(1, f"<p>⭐ User rating: <b>{t['csat']}/5</b></p>")
        if t.get("advice"):
            import markdown as _md
            h.append(f"<h4 style='color:{GOLD}'>🧠 SuperAI advice</h4>"
                     + _md.markdown(t["advice"], extensions=["nl2br"]))
        elif t["status"] not in self.H.DONE:
            h.append(f"<p style='color:{GREY}'>🧠 Advice: press 'AI advice' (it is written automatically for "
                     f"tickets from the app).</p>")
        if ns:
            h.append("<h4>Notes</h4>" + "".join(f"<p><small>{dt.datetime.fromtimestamp(a):%d %b %H:%M} {esc(b)}:</small> "
                                                f"{esc(c)}</p>" for a, b, c in ns))
        if t["solution"]:
            h.append(f"<h4>Solution</h4><p>{esc(t['solution'])}</p>")
        if sim:
            h.append("<h4>💡 Solved before</h4>" + "".join(f"<p>#{s['id']} {esc(s['subject'])}<br>"
                                                         f"<span style='color:{GREEN}'>{esc(s['solution'])}</span></p>"
                                                         for s in sim))
        self.t_view.setHtml("".join(h))

    def new_ticket(self):
        d = NewTicketDialog(self)
        if d.exec():
            v = d.values()
            if v["subject"]:
                tid = self.H.create(**v)
                if tid and v.get("assigned"):          # Claude fix 2026-10-20: tell the technician at once
                    how = self.H.notify_assigned(tid)
                    self.t_inbox.setText(f"📱 Ticket #{tid} sent to {v['assigned']} ({how})" if how else
                                         f"⚠️ Nobody was notified about #{tid} - check the name and e-mail/Telegram in IT desk > Connections")
                self.refresh_tickets()

    # ---------------- Jira-style board: drag a card to another column = new status
    def _build_board(self):
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        top.addWidget(QLabel("Drag a ticket card to another column to change its status. Double-click = open it."))
        top.addStretch(1)
        self.b_who = QComboBox()
        self.b_who.addItem("Everyone")
        self.b_who.currentIndexChanged.connect(lambda _: self.refresh_board())
        top.addWidget(QLabel("Technician")); top.addWidget(self.b_who)
        v.addLayout(top)
        cols = QHBoxLayout()
        self.board = {}
        for st in ("New", "Open", "In progress", "Waiting for user", "Resolved"):
            box = QVBoxLayout()
            lab = QLabel(f"<b>{st}</b>")
            lab.setTextFormat(Qt.RichText)
            lst = TicketBoard(st, self._board_drop)
            lst.itemDoubleClicked.connect(self._board_open)
            box.addWidget(lab); box.addWidget(lst, 1)
            cols.addLayout(box)
            self.board[st] = (lab, lst)
        v.addLayout(cols, 1)
        self.tabs.addTab(w, "🗂 Board")
        self.tabs.currentChanged.connect(lambda i: self.tabs.tabText(i).endswith("Board") and self.refresh_board())

    def refresh_board(self):
        rows = self.H.search("all", limit=400)
        recent = time.time() - 7 * 86400
        who = self.b_who.currentText()
        techs = sorted({r["assigned"] for r in rows if r["assigned"]})
        if [self.b_who.itemText(i) for i in range(1, self.b_who.count())] != techs:
            self.b_who.blockSignals(True)
            self.b_who.clear(); self.b_who.addItem("Everyone"); self.b_who.addItems(techs)
            if who in techs:
                self.b_who.setCurrentText(who)
            self.b_who.blockSignals(False)
        for st, (lab, lst) in self.board.items():
            lst.clear()
            items = [r for r in rows if r["status"] == st or (st == "Resolved" and r["status"] == "Closed"
                                                             and (r["closed"] or 0) > recent)]
            if who != "Everyone":
                items = [r for r in items if r["assigned"] == who]
            lab.setText(f"<b>{st}</b> ({len(items)})")
            for r in items:
                overdue = r["status"] not in self.H.DONE and r["due"] < time.time()
                icon = {"Critical": "🔴", "High": "🟠", "Normal": "⚪", "Low": "⚫"}.get(r["priority"], "⚪")
                txt = (f"{icon} #{r['id']} {r['subject'][:60]}\n{r['requester'] or '-'} · {r['category']}"
                       + (f"\n📍 {r['place'][:40]}" if r.get("place") else "")
                       + (f"\n👤 {r['assigned']}" if r["assigned"] else "")
                       + (f"\n⏰ {self.H._due_txt(r)}" if r["status"] not in self.H.DONE else "")
                       + (" · 📷" if r.get("files") else "") + (" · 🧠" if r.get("advice") else ""))
                it = QListWidgetItem(txt)
                it.setData(Qt.UserRole, r["id"])
                if overdue:
                    it.setForeground(QColor(RED))
                lst.addItem(it)

    def _board_drop(self, tid, status):
        self.H.update(tid, status=status)
        self.H.add_note(tid, f"Moved to '{status}' on the board.")
        QTimer.singleShot(50, self.refresh_board)
        self.refresh_tickets()

    def _board_open(self, item):
        tid = item.data(Qt.UserRole)
        self.tabs.setCurrentIndex(0)
        self.t_tabs.setCurrentIndex(len(FILTER_TABS) - 1)      # "All" tab, so the ticket is always visible
        self.refresh_tickets()
        for r in range(self.t_table.rowCount()):
            if self.t_table.item(r, 0) and self.t_table.item(r, 0).text() == str(tid):
                self.t_table.selectRow(r)
                break

    # ---------------- employee tickets (IT Help app / [IT-TICKET] e-mails)
    def _inbox_state(self):
        from core.config import config
        from tools import ticket_inbox as TI
        last = config.get("helpdesk_last_scan")
        txt = ("auto ON" if config.get("helpdesk_auto_scan") else "auto off") + \
              (f" · last check {dt.datetime.fromtimestamp(last):%H:%M}" if last else "")
        if TI.watcher and TI.watcher.last:
            txt += f" ({TI.watcher.last})"
        self.t_inbox.setText(txt)

    def check_inbox(self):
        from tools import ticket_inbox as TI
        TI.start()
        self.t_inbox.setText("checking Outlook…")

        def done(r):
            if isinstance(r, Exception):
                QMessageBox.warning(self, "Inbox", f"Could not read Outlook: {r}")
            else:
                self.t_inbox.setText(f"{r['new']} new ticket(s), {r['updates']} repl(ies), {r['acks']} 'received' "
                                     f"replies sent - AI advice is being written…")
            self.refresh_tickets()
        self._run(lambda: TI.scan(days=7), done)

    def write_advice(self):
        tid = self._sel_id()
        if not tid:
            return
        from tools import ticket_inbox as TI
        self.t_view.append(f"<p style='color:{GOLD}'>🧠 SuperAI is looking at the problem (and photos)… "
                           f"this takes about a minute.</p>")
        self._run(lambda: TI.make_advice(tid), lambda r: (self.show_ticket() if self._sel_id() == tid else None))

    def tell_user_fixed(self):
        tid = self._sel_id()
        t = self.H.get(tid) if tid else None
        if not t:
            return
        if not t["email"]:
            QMessageBox.information(self, "Tell user", "This ticket has no e-mail address.")
            return
        from core.config import config
        sol = t["solution"]
        if not sol:
            sol, ok = QInputDialog.getMultiLineText(self, "Tell user: fixed", "What was done? (also saved as the "
                                                                              "ticket solution)")
            if not ok or not sol.strip():
                return
            self.H.update(tid, status="Resolved", solution=sol.strip())
        first = (t["requester"] or "").split(" ")[0] or "colleague"
        body = (f"Dear {first},\n\nYour IT request #{t['id']} ({t['subject']}) has been resolved.\n\n"
                f"What we did: {sol.strip()}\n\nIf the problem comes back, just reply to this e-mail.\n\n"
                f"How happy are you with our help? Reply with one number: 5 = very happy ... 1 = not happy.\n\n"
                f"Best regards,\n{config.get('helpdesk_team_name') or 'IT Support'}")
        try:
            from tools.office import outlook_send
            my_email = config.get("helpdesk_own_email") or config.get("email_address") or ""
            r = outlook_send(t["email"], f"[Ticket #{t['id']}] Resolved: {t['subject'][:80]}", body,
                             send_now=True, cc=my_email)
            self.H.add_note(tid, f"User informed by e-mail: {r}")
            self.H.update(tid, status="Resolved")
        except Exception as e:
            QMessageBox.warning(self, "Tell user", str(e))
        self.refresh_tickets(); self.show_ticket()

    def name_place(self):
        """Give the GPS spot of this ticket a name (office / site) - later tickets near it show the name."""
        tid = self._sel_id()
        t = self.H.get(tid) if tid else None
        from tools import geo, ticket_inbox as TI
        g = geo.parse(t.get("gps") or "") if t else None
        if not g:
            QMessageBox.information(self, "Place", "This ticket has no phone location.")
            return
        name, ok = QInputDialog.getText(self, "Name this place", "Name for this place (e.g. C2 Tower, Site 12 - "
                                        "Al Reem, Warehouse Mussafah):", text=(t.get("location") or ""))
        if not ok or not name.strip():
            return
        radius, ok = QInputDialog.getInt(self, "Name this place", "Area size in metres (office tower ~150, "
                                         "big site ~500):", 300, 50, 5000)
        if not ok:
            return
        geo.add_place(name, g[0], g[1], radius)
        n = TI.refresh_places()
        self.show_ticket(); self.refresh_tickets()
        self.t_inbox.setText(f"📍 '{name}' saved - {n} ticket(s) updated")

    def employee_app(self):
        EmployeeAppDialog(self).exec()

    def save_ticket(self):
        tid = self._sel_id()
        if tid:
            before = (self.H.get(tid) or {}).get("assigned") or ""
            self.H.update(tid, status=self.t_new_status.currentText(), priority=self.t_new_prio.currentText(),
                          assigned=self.t_assign.text().strip())
            if self.t_assign.text().strip() and self.t_assign.text().strip().lower() != before.lower():
                how = self.H.notify_assigned(tid)
                if how:
                    self.t_inbox.setText(f"📱 Ticket #{tid} sent to {self.t_assign.text().strip()} ({how})")
                else:                                  # Claude fix 2026-10-20: no more silent failure
                    self.t_inbox.setText(f"⚠️ Nobody was notified about #{tid} - check the name and "
                                         f"e-mail/Telegram in IT desk > Connections")
            for kid in __import__("tools.ticket_inbox", fromlist=["x"]).linked(tid):   # outage: close children too
                if self.t_new_status.currentText() in self.H.DONE and kid["status"] not in self.H.DONE:
                    self.H.update(kid["id"], status=self.t_new_status.currentText(),
                                  solution=(self.H.get(tid) or {}).get("solution") or f"Fixed with ticket #{tid}")
            self.refresh_tickets()
            self.show_ticket()

    def add_note(self):
        tid = self._sel_id()
        if tid and self.t_note.text().strip():
            self.H.add_note(tid, self.t_note.text().strip())
            self.t_note.clear()
            self.show_ticket()

    def close_ticket(self):
        tid = self._sel_id()
        if not tid:
            return
        sol, ok = QInputDialog.getMultiLineText(self, "Close ticket", "What fixed it? (SuperAI remembers this for "
                                                                    "similar problems)")
        if ok and sol.strip():
            self.H.update(tid, status="Closed", solution=sol.strip())
            self.refresh_tickets()
            self.show_ticket()

    def import_outlook(self):
        days, ok = QInputDialog.getInt(self, "Import from Outlook", "Read IT requests from the last … days", 3, 1, 30)
        if not ok:
            return
        self.t_stats.setText("reading Outlook…")
        # Outlook COM must run on the UI thread (it asks permission with a popup)
        try:
            new, skipped = self.H.import_outlook(days)
            QMessageBox.information(self, "Outlook", f"{new} new ticket(s) created, {skipped} non-IT emails ignored.")
        except Exception as e:
            QMessageBox.warning(self, "Outlook", str(e))
        self.refresh_tickets()

    def make_report(self):
        month, ok = QInputDialog.getText(self, "Monthly IT report", "Month (YYYY-MM):", text=dt.date.today().strftime("%Y-%m"))
        if not ok:
            return

        def done(r):
            if isinstance(r, Exception):
                QMessageBox.warning(self, "Report", str(r))
                return
            x, d, st = r
            QMessageBox.information(self, "Report", f"Ready ({st['total']} tickets):\n{x}\n{d}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(x)))
        self._run(lambda: self.H.make_report(month.strip()), done)

    # ================================================================ SCRIPTS
    def _build_scripts(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.s_task = QLineEdit()
        self.s_task.setPlaceholderText("Describe the script in your own words, e.g. 'list all users who did not "
                                       "log in for 90 days and export to Excel'")
        mk = QPushButton("🧠 Make script")
        mk.clicked.connect(lambda: self.s_task.text().strip() and self._ai(
            f"Write a PowerShell script for me: {self.s_task.text().strip()}. Prefer read-only. Explain every part "
            f"in simple words, then script_save it and script_check it. Do NOT run it."))
        row.addWidget(self.s_task, 1)
        row.addWidget(mk)
        v.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.s_table = _table(["Script", "Description", "Risk", "Runs", "Last"])
        self.s_table.itemSelectionChanged.connect(self.show_script)
        split.addWidget(self.s_table)
        right = QWidget()
        rv = QVBoxLayout(right)
        self.s_risk = QLabel("")
        self.s_risk.setTextFormat(Qt.RichText)
        self.s_risk.setWordWrap(True)
        rv.addWidget(self.s_risk)
        self.s_code = QPlainTextEdit()
        self.s_code.setReadOnly(True)
        self.s_code.setStyleSheet("font-family:Consolas;font-size:10pt")
        rv.addWidget(self.s_code, 2)
        r = QHBoxLayout()
        for text, fn in (("🧪 Test (-WhatIf)", lambda: self.run_script(True)), ("▶ Run for real", lambda: self.run_script(False)),
                         ("🧠 Explain", lambda: self._sel_script() and self._ai(
                             f"Use script_check('{self._sel_script()}') and explain line by line in simple words "
                             f"what it does and what could go wrong.")),
                         ("📂 Open folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.S.DIR))),
                         ("🗑 Delete", self.delete_script)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r.addWidget(b)
        rv.addLayout(r)
        self.s_out = QPlainTextEdit()
        self.s_out.setReadOnly(True)
        self.s_out.setStyleSheet("font-family:Consolas;font-size:9.5pt")
        rv.addWidget(self.s_out, 1)
        split.addWidget(right)
        split.setSizes([480, 870])
        v.addWidget(split, 1)
        self.tabs.addTab(w, "📜 Scripts")

    def refresh_scripts(self):
        ix = self.S._index()
        t = self.s_table
        t.setRowCount(len(ix))
        for i, (n, m) in enumerate(sorted(ix.items())):
            risk = m.get("risk", "")
            t.setItem(i, 0, _item(n, bold=True))
            t.setItem(i, 1, _item(m.get("description", "")))
            t.setItem(i, 2, _item(risk.split(" ")[0], RED if risk.startswith("HIGH") else GOLD if risk.startswith("MED") else GREEN))
            t.setItem(i, 3, _item(m.get("runs", 0)))
            t.setItem(i, 4, _item(m.get("last_result", "")))

    def _sel_script(self):
        r = self.s_table.currentRow()
        it = self.s_table.item(r, 0) if r >= 0 else None
        return it.text() if it else None

    def show_script(self):
        n = self._sel_script()
        if not n:
            return
        try:
            code, meta = self.S.load(n)
        except Exception as e:
            self.s_code.setPlainText(str(e))
            return
        chk = self.S.check(code)
        col = RED if chk["level"].startswith("HIGH") else GOLD if chk["level"].startswith("MED") else GREEN
        lines = "".join(f"<br>line {i}: <b>{lab}</b> {s.replace('<', '&lt;')}" for i, lab, s in chk["findings"][:12])
        self.s_risk.setText(f"<b>{n}</b> - {meta.get('description', '')}<br>Risk: <b style='color:{col}'>"
                            f"{chk['level']}</b>{lines}")
        self.s_code.setPlainText(code + ("\n\n# ---- explanation ----\n# " + meta["explanation"].replace("\n", "\n# ")
                                         if meta.get("explanation") else ""))

    def run_script(self, test):
        n = self._sel_script()
        if not n:
            return
        self.s_out.setPlainText(("TEST run" if test else "REAL run") + " … (permission popup will appear)")
        try:
            rc, out = self.S.run(n, test)                 # permission popup must be on the UI thread
            self.s_out.setPlainText(f"exit code {rc}\n{out}")
        except Exception as e:
            self.s_out.setPlainText(str(e))
        self.refresh_scripts()

    def delete_script(self):
        n = self._sel_script()
        if n and QMessageBox.question(self, "Delete", f"Delete script '{n}'?") == QMessageBox.Yes:
            self.S.delete(n)
            self.refresh_scripts()

    # ================================================================ MICROSOFT 365
    def _build_m365(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.m_status = QLabel("")
        self.m_status.setTextFormat(Qt.RichText)
        self.m_status.setWordWrap(True)
        v.addWidget(self.m_status)
        row = QHBoxLayout()
        for key, (title, _) in self.X.REPORTS.items():
            b = QPushButton({"intune": "💻 Intune devices", "not_in_intune": "❗ Not in Intune (Entra)",
                             "ad_not_in_intune": "🏢 AD PCs not in Intune", "licenses": "🔑 Licences",
                             "mfa": "🔐 MFA status", "stale": "💤 Inactive users"}[key])
            b.clicked.connect(lambda _=False, k=key: self.load_report(k))
            row.addWidget(b)
        pr = QPushButton("💰 Prices")
        pr.setToolTip("Licence price per user per month - to show the money")
        pr.clicked.connect(lambda: __import__("ui.it_tabs", fromlist=["x"]).LicencePricesDialog(self).exec())
        row.addWidget(pr)
        sv = QPushButton("💰 Savings")
        sv.clicked.connect(lambda: self._ai("Use m365_license_savings and give me a short management summary: how "
                                            "much money we can save per month and per year, which licences to "
                                            "remove first, and what to check with HR before removing."))
        row.addWidget(sv)
        ai = QPushButton("🧠 What should I fix first?")
        ai.clicked.connect(lambda: self._ai("Use m365_overview and tell me the top 5 things to fix in our Microsoft 365 "
                                            "/ Intune, why they matter, and exact step-by-step how to fix each in the "
                                            "admin portals."))
        row.addWidget(ai)
        row.addStretch(1)
        v.addLayout(row)
        self.m_title = QLabel("")
        v.addWidget(self.m_title)
        self.m_table = _table(["-"])
        v.addWidget(self.m_table, 1)
        exp = QPushButton("💾 Export this table to Excel")
        exp.clicked.connect(self.export_m365)
        v.addWidget(exp)
        self.tabs.addTab(w, "☁ Microsoft 365 / Intune")
        self._m_rows = []
        self._update_m_status()

    def _update_m_status(self):
        if self.X.connected():
            self.m_status.setText(f"<b style='color:{GREEN}'>● Connected</b> to Microsoft 365 (read-only).")
        else:
            self.m_status.setText(f"<b style='color:{GOLD}'>● Not connected.</b> One-time setup: see "
                                  f"<b>M365_SETUP.md</b> in the SuperAI folder, then Connections tab → "
                                  f"'Sign in to Microsoft 365'. SuperAI can only READ - it cannot change your tenant.")

    def load_report(self, key):
        title, fn = self.X.REPORTS[key]
        self.m_title.setText(f"loading {title}…")
        if key == "ad_not_in_intune":                       # asks permission -> UI thread
            try:
                self._show_rows(title, fn())
            except Exception as e:
                self.m_title.setText(str(e))
            return

        def done(r):
            if isinstance(r, Exception):
                self.m_title.setText(f"⚠ {r}")
            else:
                self._show_rows(title, r)
        self._run(fn, done)

    def _show_rows(self, title, rows):
        self._m_rows = rows
        self.m_title.setText(f"{title}: {len(rows)}")
        t = self.m_table
        cols = list(rows[0].keys()) if rows else ["(nothing found)"]
        t.setColumnCount(len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, c in enumerate(cols):
                val = r.get(c)
                col = None
                if c == "Problems":
                    col = GREEN if val == "OK" else RED
                elif c in ("MFA registered", "Encrypted") and val is False:
                    col = RED
                elif c == "Unused" and isinstance(val, int) and val > 0:
                    col = GOLD
                t.setItem(i, j, _item("" if val is None else val, col))

    def export_m365(self):
        if not self._m_rows:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Excel", os.path.expanduser("~/Documents/M365_report.xlsx"),
                                              "Excel (*.xlsx)")
        if path:
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            cols = list(self._m_rows[0].keys())
            ws.append(cols)
            for r in self._m_rows:
                ws.append([str(r.get(c)) if isinstance(r.get(c), (list, dict)) else r.get(c) for c in cols])
            wb.save(path)
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # ================================================================ CONNECTIONS
    def _build_connections(self):
        from core.config import config
        w = QWidget()
        v = QVBoxLayout(w)
        # --- Telegram
        g = QGroupBox("📱 Phone notifications (Telegram)")
        f = QFormLayout(g)
        f.addRow(QLabel("Telegram → @BotFather → /newbot → copy the token here → open your new bot and send 'hi' → "
                        "press 'Find my chat'. Then you get price alerts, READY trade plans, news warnings, overdue "
                        "tickets and good jobs on your phone."))
        self.c_tg = QLineEdit(config.get("telegram_token", ""))
        self.c_tg.setEchoMode(QLineEdit.Password)
        self.c_tg_state = QLabel("chat: " + (config.get("telegram_chat_id") or "not found yet"))
        r = QHBoxLayout()
        b1 = QPushButton("Find my chat")
        b1.clicked.connect(self.tg_find)
        b2 = QPushButton("Send test")
        b2.clicked.connect(self.tg_test)
        r.addWidget(self.c_tg, 1); r.addWidget(b1); r.addWidget(b2); r.addWidget(self.c_tg_state)
        f.addRow("Bot token", r)
        self.c_tg2 = QCheckBox("Answer my phone messages (chat with this SuperAI from Telegram - only my chat, "
                               "read & advise only)")
        self.c_tg2.setChecked(config.get("telegram_two_way", True))
        f.addRow(self.c_tg2)
        v.addWidget(g)
        # --- M365
        g = QGroupBox("☁ Microsoft 365 / Intune (read-only)")
        f = QFormLayout(g)
        self.c_tenant = QLineEdit(config.get("m365_tenant_id", ""))
        self.c_client = QLineEdit(config.get("m365_client_id", ""))
        f.addRow("Tenant ID", self.c_tenant)
        f.addRow("Client (app) ID", self.c_client)
        r = QHBoxLayout()
        b = QPushButton("Sign in to Microsoft 365")
        b.clicked.connect(self.m365_login)
        self.c_m365_state = QLabel("connected" if self.X.connected() else "not connected")
        h = QPushButton("Setup guide")
        h.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "M365_SETUP.md"))))
        r.addWidget(b); r.addWidget(h); r.addWidget(self.c_m365_state, 1)
        f.addRow(r)
        v.addWidget(g)
        # --- phone sync
        g = QGroupBox("🔄 Phone → laptop sync (Google Drive)")
        f = QFormLayout(g)
        f.addRow(QLabel("Google Cloud project 'SuperAI' → APIs & Services → Credentials → Create OAuth client → "
                        "Desktop app → download JSON. Choose it here and sign in with the same Gmail as the phone."))
        r = QHBoxLayout()
        self.c_gfile = QLineEdit(config.get("google_client_file", ""))
        pick = QPushButton("Choose JSON…")
        pick.clicked.connect(self.pick_google)
        r.addWidget(self.c_gfile, 1); r.addWidget(pick)
        f.addRow("Client file", r)
        r = QHBoxLayout()
        b = QPushButton("Sign in to Google")
        b.clicked.connect(self.google_login)
        s = QPushButton("Sync now")
        s.clicked.connect(self.phone_sync)
        self.c_g_state = QLabel(config.get("google_email", "") or "not signed in")
        r.addWidget(b); r.addWidget(s); r.addWidget(self.c_g_state, 1)
        f.addRow(r)
        v.addWidget(g)
        from ui.it_tabs import TechniciansBox
        v.addWidget(TechniciansBox())
        from ui.itdesk_sync_ui import SharedDeskBox
        v.addWidget(SharedDeskBox(after_change=self.refresh_tickets))
        # --- Google Drive backup + phone view
        g = QGroupBox("☁ Google Drive backup (everything) + phone view")
        f = QFormLayout(g)
        f.addRow(QLabel("Uses the same Google sign-in as Phone sync above. Phone view updated ~1 min after any change, full "
                        "backup every 2 h and "
                        "when you close SuperAI. Handovers / returns / ticket updates done on the phone are applied here "
                        "automatically. API keys / passwords / sign-ins are NOT uploaded."))
        self.c_cloud = QCheckBox("Automatic backup to Google Drive")
        self.c_cloud.setChecked(config.get("cloud_auto", True))
        self.c_cloud.toggled.connect(lambda on: config.set("cloud_auto", on))
        f.addRow(self.c_cloud)
        r = QHBoxLayout()
        b = QPushButton("☁ Backup now"); b.clicked.connect(self.cloud_backup)
        rs = QPushButton("📥 Restore from Google Drive…"); rs.clicked.connect(self.cloud_restore)
        from tools import cloud_backup as CB
        last = config.get("cloud_last")
        self.c_cloud_state = QLabel(CB.last_result["text"] or (f"last backup {dt.datetime.fromtimestamp(last):%d %b %H:%M}"
                                                              if last else "no backup yet"))
        r.addWidget(b); r.addWidget(rs); r.addWidget(self.c_cloud_state, 1)
        f.addRow(r)
        v.addWidget(g)
        # --- misc
        g = QGroupBox("⚙ Daily")
        f = QFormLayout(g)
        self.c_brief = QLineEdit(config.get("market_brief_time", "08:30"))
        self.c_balance = QLineEdit(str(config.get("account_balance") or ""))
        self.c_jobs = QCheckBox("Search jobs every morning")
        self.c_jobs.setChecked(config.get("career_daily", True))
        self.c_maxtr = QSpinBox()
        self.c_maxtr.setRange(1, 50)
        self.c_maxtr.setValue(int(config.get("journal_max_trades_day", 6)))
        f.addRow("Morning brief time (empty = off)", self.c_brief)
        f.addRow("Trading balance (if MT5 closed)", self.c_balance)
        f.addRow("Max trades per day (journal)", self.c_maxtr)
        f.addRow(self.c_jobs)
        v.addWidget(g)
        save = QPushButton("💾 Save connections")
        save.clicked.connect(self.save_connections)
        v.addWidget(save)
        v.addStretch(1)
        self.tabs.addTab(w, "🔗 Connections")

    def cloud_backup(self):
        from tools import cloud_backup as CB
        self.c_cloud_state.setText("uploading to Google Drive…")

        def done(r):
            self.c_cloud_state.setText(f"⚠ {r}" if isinstance(r, Exception) else str(r))
        self._run(lambda: CB.backup_now(full=True), done)

    def cloud_restore(self):
        from tools import cloud_backup as CB
        if QMessageBox.question(self, "Restore", "Download the last laptop backup from Google Drive and put it back "
                                "when SuperAI starts next time?\n\nYour current data is kept in data\\before_restore_… "
                                "(nothing is lost).") != QMessageBox.Yes:
            return

        def done(r):
            if isinstance(r, Exception):
                QMessageBox.warning(self, "Restore", str(r))
            else:
                QMessageBox.information(self, "Restore", f"Backup from {r} downloaded. Close SuperAI and open it again "
                                                         f"- the data is restored at start.")
        self._run(CB.download_for_restore, done)

    def save_connections(self):
        from core.config import config
        config.set("telegram_token", self.c_tg.text().strip())
        config.set("telegram_two_way", self.c_tg2.isChecked())
        config.set("m365_tenant_id", self.c_tenant.text().strip())
        config.set("m365_client_id", self.c_client.text().strip())
        config.set("google_client_file", self.c_gfile.text().strip())
        config.set("market_brief_time", self.c_brief.text().strip())
        try:
            config.set("account_balance", float(self.c_balance.text().replace(",", "")) if self.c_balance.text().strip() else None)
        except ValueError:
            pass
        config.set("career_daily", self.c_jobs.isChecked())
        config.set("journal_max_trades_day", self.c_maxtr.value())
        QMessageBox.information(self, "Connections", "Saved.")

    def tg_find(self):
        self.save_connections()
        from tools import notify
        try:
            cid, name = notify.find_chat_id()
            self.c_tg_state.setText(f"chat {cid} ({name}) ✓")
        except Exception as e:
            QMessageBox.warning(self, "Telegram", str(e))

    def tg_test(self):
        from tools import notify
        try:
            notify.send_to_phone("✅ SuperAI is connected to your phone.")
            self.c_tg_state.setText("test sent ✓")
        except Exception as e:
            QMessageBox.warning(self, "Telegram", str(e))

    def m365_login(self):
        self.save_connections()
        try:
            flow = self.X.open_browser_login()
        except Exception as e:
            QMessageBox.warning(self, "Microsoft 365", str(e))
            return
        QMessageBox.information(self, "Microsoft 365 sign-in",
                                f"A browser opened at {flow.get('verification_uri')}.\n\nEnter this code:  "
                                f"{flow.get('user_code')}\n\nSign in with your admin account and accept. "
                                f"SuperAI waits in the background.")
        self.c_m365_state.setText(f"waiting for code {flow.get('user_code')} …")

        def done(r):
            if isinstance(r, Exception):
                self.c_m365_state.setText(f"⚠ {r}")
            else:
                self.c_m365_state.setText(f"connected as {r.get('userPrincipalName')} ✓")
                self._update_m_status()
        self._run(lambda: self.X.finish_login(flow), done)

    def pick_google(self):
        p, _ = QFileDialog.getOpenFileName(self, "Google OAuth client (Desktop app) JSON", os.path.expanduser("~/Downloads"),
                                           "JSON (*.json)")
        if p:
            self.c_gfile.setText(p.replace("/", "\\"))

    def google_login(self):
        self.save_connections()
        from tools import phone_sync
        self.c_g_state.setText("browser opened - sign in there…")
        def done(r):
            self.c_g_state.setText(f"⚠ {r}" if isinstance(r, Exception) else f"{r} ✓")
            if not isinstance(r, Exception):            # signed in -> shared IT desk: use old data / start new
                from ui.itdesk_sync_ui import ask_workspace
                ask_workspace(self, quiet=False, after=self.refresh_tickets)
        self._run(phone_sync.login, done)

    def phone_sync(self):
        from tools import phone_sync
        self.c_g_state.setText("syncing…")
        self._run(phone_sync.sync, lambda r: self.c_g_state.setText(f"⚠ {r}" if isinstance(r, Exception) else str(r)))
