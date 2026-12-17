"""🏢 Company Profiles tab - vendor profiles from Outlook, sorted by category, with AI reviews."""
import os
import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
                               QLineEdit, QListWidget, QTextBrowser, QSplitter, QMessageBox,
                               QInputDialog, QFileDialog)

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT

CATS = ["All", "ERP", "Hardware", "Software", "Telecom", "Services", "Other"]


def esc(s):
    return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")


class VendorsTab(QWidget):
    def __init__(self, ask_ai=None, run_bg=None):
        super().__init__()
        from tools import vendors
        self.V = vendors
        self.ask_ai = ask_ai
        self.run_bg = run_bg
        v = QVBoxLayout(self)

        row = QHBoxLayout()
        self.cat = QComboBox(); self.cat.addItems(CATS); self.cat.currentTextChanged.connect(self.refresh)
        self.search = QLineEdit(); self.search.setPlaceholderText("🔍 company, subject, category…")
        self.search.textChanged.connect(self.refresh)
        scan = QPushButton("📥 Scan Outlook"); scan.clicked.connect(self.scan)
        scan.setStyleSheet(f"background:{GOLD};color:#111;font-weight:bold;padding:6px")
        row.addWidget(QLabel("Category")); row.addWidget(self.cat)
        row.addWidget(self.search, 1); row.addWidget(scan)
        v.addLayout(row)

        self.info = QLabel("Reads your Outlook and saves company profiles / catalogues / quotations, sorted by type. "
                           "Say in chat: 'scan my email for company profiles', or 'show me ERP companies'.")
        self.info.setStyleSheet(f"color:{GREY}"); self.info.setWordWrap(True)
        v.addWidget(self.info)

        split = QSplitter(Qt.Horizontal)
        self.table = _table(["Company", "Category", "Received", "Files", "★", "Subject"])
        self.table.itemSelectionChanged.connect(self.show_detail)
        split.addWidget(self.table)

        right = QWidget(); rv = QVBoxLayout(right)
        self.detail = QTextBrowser(); rv.addWidget(self.detail, 1)
        self.files = QListWidget(); self.files.itemDoubleClicked.connect(self.open_sel_file)
        rv.addWidget(QLabel("Files (double-click to open):")); rv.addWidget(self.files)
        r2 = QHBoxLayout()
        for text, fn in (("📄 Open file", self.open_sel_file), ("🧠 Company advice / review", self.advice),
                         ("➕ Add manually", self.add), ("🗑 Remove", self.remove)):
            b = QPushButton(text); b.clicked.connect(fn); r2.addWidget(b)
        rv.addLayout(r2)
        split.addWidget(right)
        split.setSizes([680, 520])
        v.addWidget(split, 1)

        self.rows = []
        self.refresh()

    def refresh(self):
        self.rows = self.V.vendors(self.cat.currentText(), self.search.text().strip())
        t = self.table
        t.setRowCount(len(self.rows))
        for i, x in enumerate(self.rows):
            when = dt.datetime.fromtimestamp(x["received"]).strftime("%d %b %Y")
            t.setItem(i, 0, _item(x["company"])); t.item(i, 0).setData(Qt.UserRole, x["id"])
            t.setItem(i, 1, _item(x["category"], GOLD))
            t.setItem(i, 2, _item(when))
            t.setItem(i, 3, _item(str(len(x["files"]))))
            t.setItem(i, 4, _item("★" * (x["rating"] or 0), GOLD))
            t.setItem(i, 5, _item((x["subject"] or "")[:70]))
        self.info.setText(f"{len(self.rows)} profiles" + (f" in {self.cat.currentText()}" if self.cat.currentText() != "All" else ""))

    def _sel(self):
        r = self.table.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def show_detail(self):
        x = self._sel()
        self.files.clear()
        if not x:
            self.detail.clear(); return
        when = dt.datetime.fromtimestamp(x["received"]).strftime("%d %b %Y %H:%M")
        html = [f"<b style='color:{GOLD};font-size:14px'>{esc(x['company'])}</b> &nbsp; [{esc(x['category'])}]",
                f"<br>{esc(x['email'])} · {when}<br><b>{esc(x['subject'])}</b><br>"]
        if x["rating"]:
            html.append(f"<br>Rating: <b style='color:{GOLD}'>{'★' * x['rating']}</b>")
        if x["advice"]:
            html.append(f"<br><br><b>🧠 SuperAI review:</b><br>{esc(x['advice'])}")
        self.detail.setHtml("".join(html))
        for f in x["files"]:
            self.files.addItem(os.path.basename(f))

    def open_sel_file(self, *a):
        x = self._sel()
        if not x or not x["files"]:
            return
        i = self.files.currentRow()
        path = x["files"][i if 0 <= i < len(x["files"]) else 0]
        if not self.V.open_file(path):
            QMessageBox.warning(self, "Open", "Could not open:\n" + path)

    def advice(self):
        x = self._sel()
        if not x:
            QMessageBox.information(self, "Select", "Select a company first."); return
        if not self.ask_ai:
            return
        self.ask_ai(
            f"Research the company '{x['company']}' (use web search). Tell me: how long in business, reputation and "
            f"customer reviews, any red flags, and how good they are as an IT supplier in the UAE. "
            f"Give a rating out of 5 and a clear recommendation (deal with them / be careful / avoid). "
            f"Then call save_company_review(id={x['id']}, advice='...', rating=N) to save it. Keep it short and honest.")
        mw = getattr(self, "_mainwin", None)
        if mw is not None:
            try:
                mw.show(); mw.raise_(); mw.activateWindow()
            except Exception:
                pass

    def scan(self):
        self.info.setText("📥 Reading your Outlook… (allow the permission popup if it appears)")

        def done(r):
            if isinstance(r, Exception):
                self.info.setText(f"⚠ {r}")
            else:
                new, scanned = r
                self.info.setText(f"Scanned {scanned} emails · {new} new profiles saved.")
            self.refresh()
        if self.run_bg:
            self.run_bg(lambda: self.V.scan_outlook(days=90), done)
        else:
            done(self.V.scan_outlook(days=90))

    def add(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a company profile (PDF/Word)", "",
                                           "Documents (*.pdf *.docx *.doc *.pptx *.xlsx);;All files (*.*)")
        if not f:
            return
        company, ok = QInputDialog.getText(self, "Company", "Company name:")
        if not ok or not company.strip():
            return
        cat, ok = QInputDialog.getItem(self, "Category", "Type:", CATS[1:], 0, False)
        if not ok:
            return
        self.V.add_manual(company.strip(), cat, f)
        self.refresh()

    def remove(self):
        x = self._sel()
        if x and QMessageBox.question(self, "Remove", f"Remove {x['company']} from the list?") == QMessageBox.Yes:
            self.V.remove(x["id"]); self.refresh()
