"""📑 Contracts tab - track du / Etisalat (e&) and any renewable contract. Warns 3 months before
expiry and when expired; Renew moves the expiry forward and records it. All on one tab."""
import datetime as dt

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QLineEdit,
                               QDialog, QFormLayout, QDialogButtonBox, QDateEdit, QCheckBox, QMessageBox, QFileDialog, QMenu)

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT

CTYPES = ["Telecom", "Internet / Leased line", "AMC / Support", "Software", "Insurance", "Rent", "Other"]
STATUS_COLOR = {"Expired": RED, "Expiring": GOLD, "Active": GREEN, "No date": GREY}


def _qdate(iso):
    d = None
    try:
        d = dt.date.fromisoformat((iso or "")[:10])
    except Exception:
        pass
    return QDate(d.year, d.month, d.day) if d else QDate.currentDate()


class ContractDialog(QDialog):
    def __init__(self, parent=None, c=None):
        super().__init__(parent)
        self.setWindowTitle("Contract")
        self.resize(430, 360)
        f = QFormLayout(self)
        c = c or {}
        self.provider = QLineEdit(c.get("provider", ""))
        self.name = QLineEdit(c.get("name", ""))
        self.account = QLineEdit(c.get("account", ""))
        self.main_account = QLineEdit(c.get("main_account", ""))
        self.service_no = QLineEdit(c.get("service_no", ""))
        self.location = QLineEdit(c.get("location", ""))
        self.ctype = QComboBox(); self.ctype.addItems(CTYPES)
        if c.get("ctype"):
            self.ctype.setCurrentText(c["ctype"])
        self.cost = QLineEdit(c.get("cost", ""))
        self.note = QLineEdit(c.get("note", ""))

        self.s_has = QCheckBox("known"); self.s_has.setChecked(bool(c.get("start")))
        self.start = QDateEdit(); self.start.setCalendarPopup(True); self.start.setDisplayFormat("yyyy-MM-dd")
        self.start.setDate(_qdate(c.get("start")))
        self.e_has = QCheckBox("known"); self.e_has.setChecked(bool(c.get("expiry")))
        self.expiry = QDateEdit(); self.expiry.setCalendarPopup(True); self.expiry.setDisplayFormat("yyyy-MM-dd")
        self.expiry.setDate(_qdate(c.get("expiry")))

        srow = QHBoxLayout(); srow.addWidget(self.start, 1); srow.addWidget(self.s_has)
        erow = QHBoxLayout(); erow.addWidget(self.expiry, 1); erow.addWidget(self.e_has)
        sw = QWidget(); sw.setLayout(srow); ew = QWidget(); ew.setLayout(erow)

        f.addRow("Provider *", self.provider)
        f.addRow("Main account", self.main_account)
        f.addRow("Service / name", self.name)
        f.addRow("Sub-account / Contract No.", self.account)
        f.addRow("Service number", self.service_no)
        f.addRow("Location / site", self.location)
        f.addRow("Type", self.ctype)
        f.addRow("Start date", sw)
        f.addRow("Expiry date", ew)
        f.addRow("Cost", self.cost)
        f.addRow("Note", self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return {
            "provider": self.provider.text().strip(),
            "name": self.name.text().strip(),
            "account": self.account.text().strip(),
            "main_account": self.main_account.text().strip(),
            "service_no": self.service_no.text().strip(),
            "location": self.location.text().strip(),
            "ctype": self.ctype.currentText(),
            "start": self.start.date().toString("yyyy-MM-dd") if self.s_has.isChecked() else "",
            "expiry": self.expiry.date().toString("yyyy-MM-dd") if self.e_has.isChecked() else "",
            "cost": self.cost.text().strip(),
            "note": self.note.text().strip(),
        }


class RenewDialog(QDialog):
    def __init__(self, parent, c):
        super().__init__(parent)
        self.setWindowTitle("Renew contract")
        f = QFormLayout(self)
        f.addRow(QLabel(f"<b>{c['provider']} {c.get('name','')}</b>"))
        self.expiry = QDateEdit(); self.expiry.setCalendarPopup(True); self.expiry.setDisplayFormat("yyyy-MM-dd")
        base = _qdate(c.get("expiry")) if c.get("expiry") else QDate.currentDate()
        self.expiry.setDate(base.addYears(1))
        self.note = QLineEdit()
        f.addRow("New expiry date", self.expiry)
        f.addRow("Note (optional)", self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)


class ContractsTab(QWidget):
    def __init__(self, ask_ai=None, run_bg=None):
        super().__init__()
        from tools import contracts
        self.C = contracts
        self.ask_ai = ask_ai
        self.run_bg = run_bg
        try:
            contracts._seed_if_empty()
        except Exception:
            pass
        v = QVBoxLayout(self)

        self.banner = QLabel("")
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.RichText)
        v.addWidget(self.banner)

        row = QHBoxLayout()
        self.flt = QComboBox(); self.flt.addItems(["All", "Expiring", "Expired", "Active", "Renewed"])
        self.flt.currentTextChanged.connect(self.refresh)
        row.addWidget(QLabel("Show")); row.addWidget(self.flt)
        scan = QPushButton("📥 Scan Outlook"); scan.clicked.connect(self.scan_outlook)
        scan.setStyleSheet(f"background:{GOLD};color:#111;font-weight:bold;padding:6px")
        row.addWidget(scan)
        scanp = QPushButton("🚀 Scan as program"); scanp.clicked.connect(self.scan_as_program)
        scanp.setStyleSheet("background:#2d6cdf;color:#fff;font-weight:bold;padding:6px")
        row.addWidget(scanp)
        clr = QPushButton("🧹 Clear imported"); clr.clicked.connect(self.clear_imported)
        row.addWidget(clr)
        row.addStretch(1)
        for text, fn, style in (("➕ Add", self.add, ""),
                                ("✏ Edit", self.edit, ""),
                                ("♻ Renew", self.renew, f"background:{GREEN};color:#06240f;font-weight:bold"),
                                ("🗑 Remove", self.remove, "")):
            b = QPushButton(text); b.clicked.connect(fn)
            if style:
                b.setStyleSheet(style + ";padding:6px")
            row.addWidget(b)
        self.b_open = QPushButton("📂 Open email"); self.b_open.clicked.connect(self.open_email)
        self.b_pdf = QPushButton("📄 Open PDF"); self.b_pdf.clicked.connect(self.open_pdf)
        self.b_addpdf = QPushButton("📎 Add PDF"); self.b_addpdf.clicked.connect(self.add_pdf)
        for b in (self.b_open, self.b_pdf, self.b_addpdf):
            row.addWidget(b)
        v.addLayout(row)

        self.table = _table(["Provider", "Main A/C", "Service", "Account / No.", "Location", "Type",
                             "Expiry", "Days left", "Cost", "Status", "Renewed", "📄"])
        self.table.doubleClicked.connect(self.edit)
        v.addWidget(self.table, 1)

        self.rows = []
        self.refresh()

    def refresh(self, *_):
        self.rows = self.C.contracts(self.flt.currentText())
        t = self.table
        t.setRowCount(len(self.rows))
        for i, c in enumerate(self.rows):
            col = STATUS_COLOR.get(c["status"], TEXT)
            t.setItem(i, 0, _item(c["provider"], bold=True)); t.item(i, 0).setData(Qt.UserRole, c["id"])
            t.setItem(i, 1, _item(c.get("main_account", "")))
            t.setItem(i, 2, _item(c["name"]))
            t.setItem(i, 3, _item(c["account"]))
            t.setItem(i, 4, _item(c.get("location", "")))
            t.setItem(i, 5, _item(c["ctype"]))
            t.setItem(i, 6, _item(c["expiry"] or "-", col))
            dleft = "" if c["days"] is None else (f"{c['days']}d" if c["days"] >= 0 else f"{-c['days']}d ago")
            t.setItem(i, 7, _item(dleft, col))
            t.setItem(i, 8, _item(c["cost"]))
            t.setItem(i, 9, _item(c["status"], col, bold=True))
            rn = f"✓ {c['renewed_count']}x ({c['last_renewed']})" if c["renewed_count"] else ""
            t.setItem(i, 10, _item(rn, GREEN if rn else GREY))
            nf = len(c.get("files") or [])
            t.setItem(i, 11, _item(f"📄 {nf}" if nf else "", GOLD if nf else GREY))
        # banner
        due = [c for c in self.C.contracts() if c["status"] in ("Expiring", "Expired")]
        exp = [c for c in due if c["status"] == "Expired"]
        soon = [c for c in due if c["status"] == "Expiring"]
        if not due:
            self.banner.setText(f"<span style='color:{GREEN}'>✓ No contracts expiring in the next 3 months.</span>")
        else:
            parts = []
            if exp:
                parts.append(f"<span style='color:{RED}'><b>{len(exp)} EXPIRED</b></span>")
            if soon:
                parts.append(f"<span style='color:{GOLD}'><b>{len(soon)} expiring within 3 months</b></span>")
            names = ", ".join(f"{c['provider']} ({c['expiry'] or 'no date'})" for c in due[:6])
            self.banner.setText("⚠ " + " · ".join(parts) + f" &nbsp; <span style='color:{GREY}'>{names}</span>")

    def clear_imported(self):
        if QMessageBox.question(self, "Clear imported",
                "Remove all Outlook-imported contracts? (Ones you added by hand stay.)") == QMessageBox.Yes:
            n = self.C.clear_imported()
            QMessageBox.information(self, "Cleared",
                f"Removed {n} imported contract(s). Now press 📥 Scan Outlook for a clean import.")
            self.refresh()

    def scan_as_program(self):
        """Run the Outlook contract scan in its OWN separate window, so SuperAI stays free."""
        from tools import agents
        r = agents.launch_task("scan_contracts", {"days": 1825})
        if r == "launched":
            self.banner.setText("🚀 Outlook scan opened in its own window — SuperAI stays free. "
                                "Allow the permission popup there if it appears; results appear here after.")
        else:
            self.banner.setText(f"<span style='color:{RED}'>Could not open it: {r}</span>")

    def scan_outlook(self):
        self.banner.setText("📥 Reading your Outlook… allow the permission popup if it appears.")

        def done(r):
            if isinstance(r, Exception):
                self.banner.setText(f"<span style='color:{RED}'>⚠ {r}</span>")
            else:
                new, scanned = r
                QMessageBox.information(self, "Outlook import",
                    f"Scanned {scanned} emails, imported {new} contract(s).\n"
                    "Please verify the expiry dates (double-click a row to edit).")
            self.refresh()
        if self.run_bg:
            self.run_bg(lambda: self.C.scan_outlook(days=1825), done)
        else:
            try:
                done(self.C.scan_outlook(days=1825))
            except Exception as e:
                done(e)

    def open_email(self):
        c = self._sel()
        if not c or not c.get("source_id"):
            QMessageBox.information(self, "Open email", "This contract has no linked e-mail (added by hand).")
            return

        def done(r):
            if isinstance(r, Exception) or r is False:
                QMessageBox.warning(self, "Open email", "Could not open the e-mail. Is Outlook open and logged in?")
        if self.run_bg:
            self.run_bg(lambda: self.C.open_email(c["source_id"]), done)
        else:
            try:
                done(self.C.open_email(c["source_id"]))
            except Exception as e:
                done(e)

    def open_pdf(self):
        import os
        c = self._sel()
        if not c:
            return
        files = c.get("files") or []
        if not files:
            QMessageBox.information(self, "PDF", "No PDF/invoice saved for this contract. Use 📎 Add PDF, or run Scan Outlook.")
            return
        if len(files) == 1:
            self.C.open_file(files[0]); return
        mnu = QMenu(self)
        for f in files:
            act = mnu.addAction(os.path.basename(f))
            act.triggered.connect(lambda _=False, pp=f: self.C.open_file(pp))
        mnu.exec(self.b_pdf.mapToGlobal(self.b_pdf.rect().bottomLeft()))

    def add_pdf(self):
        c = self._sel()
        if not c:
            QMessageBox.information(self, "Add PDF", "Select a contract first."); return
        f, _ = QFileDialog.getOpenFileName(self, "Choose a PDF / document", "",
                                           "Documents (*.pdf *.doc *.docx *.xls *.xlsx);;All files (*.*)")
        if f:
            if self.C.add_file(c["id"], f):
                QMessageBox.information(self, "Added", "File attached to this contract.")
                self.refresh()
            else:
                QMessageBox.warning(self, "Add PDF", "Could not attach the file.")

    def _sel(self):
        r = self.table.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def add(self):
        d = ContractDialog(self)
        if d.exec() == QDialog.Accepted:
            v = d.values()
            if not v["provider"]:
                QMessageBox.information(self, "Add", "Please enter the provider (e.g. du, Etisalat)."); return
            self.C.add(**v)
            self.refresh()

    def edit(self, *_):
        c = self._sel()
        if not c:
            return
        d = ContractDialog(self, c)
        if d.exec() == QDialog.Accepted:
            self.C.update(c["id"], **d.values())
            self.refresh()

    def renew(self):
        c = self._sel()
        if not c:
            QMessageBox.information(self, "Renew", "Select a contract first."); return
        d = RenewDialog(self, c)
        if d.exec() == QDialog.Accepted:
            self.C.renew(c["id"], d.expiry.date().toString("yyyy-MM-dd"), d.note.text().strip())
            QMessageBox.information(self, "Renewed",
                                    f"{c['provider']} marked renewed. New expiry: {d.expiry.date().toString('yyyy-MM-dd')}.")
            self.refresh()

    def remove(self):
        c = self._sel()
        if c and QMessageBox.question(self, "Remove", f"Remove {c['provider']} {c['name']}?") == QMessageBox.Yes:
            self.C.remove(c["id"]); self.refresh()
