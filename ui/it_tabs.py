"""
Extra IT desk tabs: 💻 Inventory · 📀 Software · ✅ Joiners / Leavers · 📡 Monitor · 👷 Technicians & 💰 prices
"""
import datetime as dt
import os
import time
import webbrowser

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QLineEdit,
                               QTextBrowser, QSplitter, QDialog, QFormLayout, QDialogButtonBox, QTextEdit,
                               QMessageBox, QInputDialog, QFileDialog, QListWidget, QListWidgetItem, QCheckBox,
                               QSpinBox, QDoubleSpinBox, QDateEdit, QPlainTextEdit, QGroupBox)
from PySide6.QtCore import QDate, QPoint, QBuffer, QByteArray, QIODevice, QMarginsF
from PySide6.QtGui import QPainter, QPen, QColor, QImage, QPageSize, QPageLayout, QTextDocument

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT

COND_COL = {"New": GREEN, "Good": TEXT, "Old": "#f08c00", "Replace": RED, "Damaged": RED}
STAT_COL = {"In stock": GREEN, "Assigned": TEXT, "Repair": "#f08c00", "Retired": GREY, "Lost": RED}


def esc(s):
    return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")


def _qdate(s):
    from tools.inventory import _date
    d = _date(s)
    return QDate(d.year, d.month, d.day) if d else QDate()


class _DateBox(QDateEdit):
    """Date field that can be empty."""
    def __init__(self, value=""):
        super().__init__()
        self.setCalendarPopup(True)
        self.setDisplayFormat("dd MMM yyyy")
        self.setSpecialValueText(" ")
        self.setMinimumDate(QDate(1990, 1, 1))
        d = _qdate(value)
        self.setDate(d if d.isValid() else self.minimumDate())

    def iso(self):
        return "" if self.date() == self.minimumDate() else self.date().toString("yyyy-MM-dd")


# ====================================================================== asset dialog
class AssetDialog(QDialog):
    def __init__(self, parent=None, a=None):
        super().__init__(parent)
        from tools import inventory as I
        self.I = I
        a = a or {}
        self.setWindowTitle(f"Asset {a.get('tag', '')}" if a else "New asset")
        self.resize(560, 640)
        f = QFormLayout(self)
        self.w = {}
        self.type = QComboBox(); self.type.addItems(I.TYPES); self.type.setCurrentText(a.get("type") or "Laptop")
        f.addRow("Type *", self.type)
        for key, label, ph in (("tag", "Asset tag", "empty = automatic (MET-LT-001)"), ("brand", "Brand", "Dell, HP, Lenovo"),
                               ("model", "Model", "Latitude 5440"), ("serial", "Serial number", "service tag / S/N"),
                               ("name", "Computer name", "MET-LT-045"), ("supplier", "Supplier", ""),
                               ("cpu", "CPU", "i7-1365U"), ("ram", "RAM", "16 GB"), ("disk", "Disk", "512 GB SSD"),
                               ("os", "OS", "Windows 11 Pro"), ("location", "Location", "C2 Tower / site / store")):
            e = QLineEdit(str(a.get(key) or "")); e.setPlaceholderText(ph)
            self.w[key] = e
            f.addRow(label, e)
        self.purchase = _DateBox(a.get("purchase")); f.addRow("Purchase date", self.purchase)
        self.warranty = _DateBox(a.get("warranty")); f.addRow("Warranty until", self.warranty)
        self.price = QDoubleSpinBox(); self.price.setRange(0, 10_000_000); self.price.setValue(float(a.get("price") or 0))
        f.addRow("Price (AED)", self.price)
        self.cond = QComboBox(); self.cond.addItems(["(auto from age)"] + I.CONDITIONS)
        if a.get("condition") in I.CONDITIONS:
            self.cond.setCurrentText(a["condition"])
        f.addRow("Condition", self.cond)
        self.notes = QTextEdit(a.get("notes") or ""); self.notes.setMaximumHeight(70)
        f.addRow("Notes", self.notes)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        v = {k: e.text().strip() for k, e in self.w.items()}
        v.update(type=self.type.currentText(), purchase=self.purchase.iso(), warranty=self.warranty.iso(),
                 price=self.price.value(), notes=self.notes.toPlainText().strip(),
                 condition="" if self.cond.currentText().startswith("(") else self.cond.currentText())
        return v


class HandoverDialog(QDialog):
    def __init__(self, parent, a):
        super().__init__(parent)
        from tools import inventory as I
        self.setWindowTitle(f"Hand over {a['tag']} - {a['type']} {a['model'] or ''}")
        self.resize(520, 560)
        f = QFormLayout(self)
        self.user, self.email, self.dept, self.loc = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit(a.get("location") or "")
        self.user.setPlaceholderText("Full name")
        self.holder = QComboBox(); self.holder.addItems(I.HOLDER_TYPES)
        self.company = QLineEdit(); self.company.setPlaceholderText("client / consultant company name")
        self.emp_id, self.mobile, self.job, self.acc = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.acc.setPlaceholderText("charger, bag, mouse, headset…")
        self.emp_id.setPlaceholderText("staff no. / company ID")
        f.addRow("Hand over to *", self.holder)
        f.addRow("Company", self.company)
        for lab, w in (("Name *", self.user), ("Staff / company ID", self.emp_id), ("Job title", self.job),
                       ("Department / project", self.dept), ("E-mail", self.email), ("Mobile", self.mobile),
                       ("Location / site", self.loc), ("Accessories", self.acc)):
            f.addRow(lab, w)
        self.date = _DateBox(I.today()); f.addRow("Date", self.date)
        self.due = _DateBox(""); f.addRow("Return by (client / consultant)", self.due)

        def holder_changed(t):
            outside = t in ("Client", "Consultant")
            self.company.setEnabled(outside)
            self.due.setEnabled(outside)
            if not outside:
                self.company.clear()
        self.holder.currentTextChanged.connect(holder_changed)
        holder_changed(self.holder.currentText())
        self.sw = QListWidget()
        for s in I.software_list():
            free = (s["seats"] - s["used"]) if s["seats"] else None
            it = QListWidgetItem(f"{s['name']}" + (f"  ({free} free of {s['seats']})" if free is not None else "")
                                 + (f"  ⚠ expires {s['expiry']}" if s["days_left"] is not None and s["days_left"] < 30 else ""))
            it.setData(Qt.UserRole, s["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.sw.addItem(it)
        f.addRow("Software to give", self.sw)
        self.note = QLineEdit(); self.note.setPlaceholderText("anything else")
        f.addRow("Note", self.note)
        self.form = QCheckBox("Show the A4 form now (sign on screen / print)"); self.form.setChecked(True)
        f.addRow(self.form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        ids = [self.sw.item(i).data(Qt.UserRole) for i in range(self.sw.count())
               if self.sw.item(i).checkState() == Qt.Checked]
        return dict(user=self.user.text().strip(), email=self.email.text().strip(), dept=self.dept.text().strip(),
                    location=self.loc.text().strip(), date=self.date.iso(), software_ids=ids,
                    note=self.note.text().strip(), form=self.form.isChecked(), emp_id=self.emp_id.text().strip(),
                    mobile=self.mobile.text().strip(), job=self.job.text().strip(), accessories=self.acc.text().strip(),
                    holder_type=self.holder.currentText(), company=self.company.text().strip(),
                    return_due=self.due.iso() if self.holder.currentText() != "METAC Staff" else "")


# ====================================================================== 💻 inventory tab
class InventoryTab(QWidget):
    def __init__(self, ask_ai=None, run_bg=None):
        super().__init__()
        from tools import inventory as I
        self.I, self.ask_ai, self.run_bg = I, ask_ai, run_bg
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        for text, fn in (("➕ Add", self.add), ("🤝 Hand over", self.handover), ("↩ Return", self.give_back),
                         ("🖨 Print form", self.print_form),
                         ("✏ Edit", self.edit), ("🔧 Repair / 🗑 Retire…", self.change_status),
                         ("☁ Import from Intune", self.from_intune), ("📥 Import Excel", self.from_excel),
                         ("📤 Export Excel", self.export)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        self.f_type = QComboBox(); self.f_type.addItems(["All types"] + I.TYPES)
        self.f_status = QComboBox(); self.f_status.addItems(["Active", "All"] + I.STATUSES)
        self.f_holder = QComboBox(); self.f_holder.addItems(["All holders"] + I.HOLDER_TYPES)
        self.f_holder.currentIndexChanged.connect(lambda _: self.refresh())
        self.f_text = QLineEdit(); self.f_text.setPlaceholderText("search tag / serial / name / model / user / dept…")
        self.f_text.returnPressed.connect(self.refresh)
        for w in (self.f_type, self.f_status):
            w.currentIndexChanged.connect(lambda _: self.refresh())
        row.addWidget(self.f_type); row.addWidget(self.f_status); row.addWidget(self.f_holder); row.addWidget(self.f_text, 1)
        v.addLayout(row)
        self.stats = QLabel(); self.stats.setTextFormat(Qt.RichText); self.stats.setWordWrap(True)
        v.addWidget(self.stats)
        split = QSplitter(Qt.Horizontal)
        self.table = _table(["Tag", "Type", "Brand / model", "Serial", "Computer", "Status", "User", "Since",
                             "Condition", "Warranty"])
        self.table.itemSelectionChanged.connect(self.show_item)
        self.table.doubleClicked.connect(lambda *_: self.edit())
        split.addWidget(self.table)
        self.view = QTextBrowser(); self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(QDesktopServices.openUrl)
        split.addWidget(self.view)
        split.setSizes([900, 420])
        v.addWidget(split, 1)
        self.refresh()

    def _sel(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def refresh(self):
        I = self.I
        st = self.f_status.currentText()
        rows = I.assets("active" if st == "Active" else ("" if st == "All" else st),
                        "" if self.f_type.currentIndex() == 0 else self.f_type.currentText(), self.f_text.text().strip())
        if self.f_holder.currentIndex() > 0:
            hk = self.f_holder.currentText()
            rows = [a for a in rows if a["status"] == "Assigned" and (a.get("holder_type") or "METAC Staff") == hk]
        sel = self._sel()
        t = self.table
        t.setRowCount(len(rows))
        for i, a in enumerate(rows):
            c = I.condition_of(a)
            w = I.warranty_left(a)
            t.setItem(i, 0, _item(a["tag"], GOLD)); t.item(i, 0).setData(Qt.UserRole, a["id"])
            t.setItem(i, 1, _item(a["type"]))
            t.setItem(i, 2, _item(f"{a['brand'] or ''} {a['model'] or ''}".strip()))
            t.setItem(i, 3, _item(a["serial"] or ""))
            t.setItem(i, 4, _item(a["name"] or ""))
            t.setItem(i, 5, _item(a["status"], STAT_COL.get(a["status"])))
            ht = a.get("holder_type") or ""
            od = a["status"] == "Assigned" and a.get("return_due") and a["return_due"] < I.today()
            t.setItem(i, 6, _item((a["user"] or "") + (f"  [{ht}{(': ' + a['company']) if a.get('company') else ''}]"
                                                        if ht in ("Client", "Consultant") else "")
                                  + (f"  ↩ {a['return_due']}" if a.get("return_due") and a["status"] == "Assigned" else ""),
                                  RED if od else ("#6db3ff" if ht in ("Client", "Consultant") else None)))
            t.setItem(i, 7, _item(a["since"] or ""))
            t.setItem(i, 8, _item(c, COND_COL.get(c)))
            t.setItem(i, 9, _item("" if w is None else ("expired" if w < 0 else f"{w} d"),
                                  RED if w is not None and w < 60 else None))
            if a["id"] == sel:
                t.selectRow(i)
        s = I.summary()
        parts = [f"<b>{k}</b> {v['total']} <span style='color:{GREEN}'>(stock {v['stock']})</span>"
                 f"{' <span style=color:#f08c00>old ' + str(v['old']) + '</span>' if v['old'] else ''}"
                 for k, v in s["by_type"]]
        extra = []
        if s.get("holders"):
            extra.append("👥 with " + ", ".join(f"{k} {v}" for k, v in s["holders"].items()))
        if s.get("overdue_returns"):
            extra.append(f"<span style='color:{RED}'>↩ {len(s['overdue_returns'])} return(s) OVERDUE</span>")
        if s["expiring"]:
            extra.append(f"<span style='color:{RED}'>📀 {len(s['expiring'])} licence(s) expiring</span>")
        if s["over_used"]:
            extra.append(f"<span style='color:{RED}'>⚠ {len(s['over_used'])} licence(s) over-used</span>")
        if s["warranty_soon"]:
            extra.append(f"🛡 {len(s['warranty_soon'])} warranty ending")
        self.stats.setText(f"Total active <b>{s['total']}</b> &nbsp;|&nbsp; " + " &nbsp;·&nbsp; ".join(parts)
                           + ("<br>" + " &nbsp; ".join(extra) if extra else ""))

    def show_item(self):
        aid = self._sel()
        a = self.I.get_asset(aid) if aid else None
        if not a:
            return
        I = self.I
        y = I.age_years(a)
        h = [f"<h3>{esc(a['tag'])} — {esc(a['type'])} {esc(a['brand'])} {esc(a['model'])}</h3>",
             f"<p><b style='color:{STAT_COL.get(a['status'], TEXT)}'>{a['status']}</b>"
             + (f" → <b>{esc(a['user'])}</b> {esc(a['email'])} since {esc(a['since'])}" if a["user"] else "")
             + (f" · <b style='color:#6db3ff'>{esc(a.get('holder_type'))}"
                f"{(': ' + esc(a.get('company'))) if a.get('company') else ''}</b>"
                if a.get("holder_type") in ("Client", "Consultant") else "")
             + (f" · return by <b>{esc(a.get('return_due'))}</b>" if a.get("return_due") else "") + "</p>",
             f"<p>SN {esc(a['serial'])} · {esc(a['name'])} · {esc(a['dept'])} · {esc(a['location'])}<br>"
             f"{esc(', '.join(x for x in (a['cpu'], a['ram'], a['disk'], a['os']) if x))}<br>"
             f"Bought {esc(a['purchase'] or '?')}" + (f" ({y:.1f} years)" if y is not None else "")
             + f" · warranty {esc(a['warranty'] or '?')} · condition <b>{I.condition_of(a)}</b>"
             + (f" · {a['price']:,.0f} AED" if a["price"] else "") + (f" · last seen {esc(a['last_seen'])}" if a["last_seen"] else "")
             + "</p>"]
        sw = I.asset_software(aid)
        if sw:
            h.append("<h4>📀 Software</h4>" + "<br>".join(f"{esc(s['name'])} (since {esc(s['given'])})" for s in sw))
        if a["notes"]:
            h.append(f"<p><i>{esc(a['notes'])}</i></p>")
        h.append("<h4>🕘 History</h4>" + "".join(
            f"<p><small>{dt.datetime.fromtimestamp(x['time']):%d %b %Y}</small> <b>{esc(x['action'])}</b> "
            f"{esc(x['user'])} {('· ' + esc(x['software'])) if x['software'] else ''} "
            f"<span style='color:{GREY}'>{esc(x['note'])}</span>"
            + (f" <small>· form {esc(x.get('form_no'))}{' ✍ signed' if x.get('sig') else ''}</small>" if x.get("form_no") else "")
            + "</p>" for x in I.history(aid)))
        try:
            from tools import helpdesk as H
            tk = [t for t in H.search("all", text=a["name"] or a["tag"], limit=50)] if (a["name"] or a["tag"]) else []
            if tk:
                h.append(f"<h4>🎫 Tickets ({len(tk)})</h4>" + "<br>".join(
                    f"#{t['id']} {esc(t['subject'][:60])} – {t['status']}" for t in tk[:10]))
        except Exception:
            pass
        self.view.setHtml("".join(h))

    def add(self):
        d = AssetDialog(self)
        if d.exec():
            v = d.values()
            try:
                self.I.add_asset(**v)
            except Exception as e:
                QMessageBox.warning(self, "Asset", f"Could not add: {e}\n(same serial number already exists?)")
            self.refresh()

    def edit(self):
        aid = self._sel()
        if not aid:
            return
        d = AssetDialog(self, self.I.get_asset(aid))
        if d.exec():
            self.I.update_asset(aid, **d.values())
            self.I._hist(aid, "Edit", "", "details changed")
            self.refresh(); self.show_item()

    def handover(self):
        aid = self._sel()
        if not aid:
            QMessageBox.information(self, "Hand over", "Select the laptop / PC / phone in the list first "
                                                       "(filter 'In stock').")
            return
        a = self.I.get_asset(aid)
        d = HandoverDialog(self, a)
        if d.exec():
            v = d.values()
            if not v["user"]:
                return
            show = v.pop("form")
            try:
                hid = self.I.handover(aid, form=False, return_hid=True, **v)
            except Exception as e:
                QMessageBox.warning(self, "Hand over", str(e))
                return
            self.refresh(); self.show_item()
            if show:
                FormDialog(self, hid).exec()

    def give_back(self):
        aid = self._sel()
        a = self.I.get_asset(aid) if aid else None
        if not a or a["status"] != "Assigned":
            QMessageBox.information(self, "Return", "Select an asset that is with a user.")
            return
        cond, ok = QInputDialog.getItem(self, "Return", f"{a['tag']} back from {a['user']}. Condition:",
                                        ["Good", "Old", "Damaged", "New"], 0, False)
        if not ok:
            return
        acc, _ = QInputDialog.getText(self, "Return", "Accessories returned (charger, bag…):")
        note, _ = QInputDialog.getText(self, "Return", "Note (damage? missing items?):")
        hid = self.I.return_asset(aid, cond, note, form=False, accessories=acc or "", return_hid=True)
        self.refresh(); self.show_item()
        FormDialog(self, hid).exec()

    def print_form(self):
        aid = self._sel()
        h = self.I.last_form(aid) if aid else None
        if not h:
            QMessageBox.information(self, "Print form", "Select an asset that was handed over or returned.")
            return
        FormDialog(self, h["id"]).exec()

    def change_status(self):
        aid = self._sel()
        if not aid:
            return
        st, ok = QInputDialog.getItem(self, "Status", "New status:", ["Repair", "In stock", "Retired", "Lost"], 0, False)
        if ok:
            note, _ = QInputDialog.getText(self, "Status", "Reason / note:")
            self.I.set_status(aid, st, note)
            self.refresh(); self.show_item()

    def from_intune(self):
        self.stats.setText("Reading Intune…")

        def done(r):
            if isinstance(r, Exception):
                QMessageBox.warning(self, "Intune", f"{r}\n\n(First: Connections > Sign in to Microsoft 365)")
            else:
                QMessageBox.information(self, "Intune", f"{r[0]} new device(s), {r[1]} updated, software counted for "
                                                        f"{r[2]} licence(s).")
            self.refresh()
        self.run_bg(self.I.import_intune, done)

    def from_excel(self):
        p, _ = QFileDialog.getOpenFileName(self, "Your inventory Excel", "", "Excel (*.xlsx *.xlsm)")
        if not p:
            return
        try:
            new, upd = self.I.import_excel(p)
            QMessageBox.information(self, "Import", f"{new} new, {upd} updated.")
        except Exception as e:
            QMessageBox.warning(self, "Import", str(e))
        self.refresh()

    def export(self):
        p = self.I.export_excel()
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))


# ====================================================================== 📀 software tab
class SoftwareDialog(QDialog):
    def __init__(self, parent=None, s=None):
        super().__init__(parent)
        from tools import inventory as I
        s = s or {}
        self.setWindowTitle(s.get("name") or "New software licence")
        self.resize(560, 600)
        f = QFormLayout(self)
        self.w = {}
        for key, label, ph in (("name", "Software *", "AutoCAD 2025, Adobe Acrobat Pro, Revit, Primavera P6…"),
                               ("vendor", "Vendor / reseller", "Autodesk, Adobe, local reseller"),
                               ("reference", "Contract / order no.", ""),
                               ("portal", "Portal website", "https://manage.autodesk.com"),
                               ("account", "Portal account (user name / e-mail)", "you@company.com"),
                               ("contact", "Renewal contact", "reseller name + phone"),
                               ("detect", "Name on PCs (for Intune count)", "autocad   (comma = several)")):
            e = QLineEdit(str(s.get(key) or "")); e.setPlaceholderText(ph)
            self.w[key] = e
            f.addRow(label, e)
        self.kind = QComboBox(); self.kind.addItems(I.SW_KINDS); self.kind.setCurrentText(s.get("kind") or "Subscription")
        f.addRow("Type", self.kind)
        self.seats = QSpinBox(); self.seats.setRange(0, 100000); self.seats.setValue(int(s.get("seats") or 0))
        f.addRow("Seats / licences", self.seats)
        self.start = _DateBox(s.get("start")); f.addRow("Start", self.start)
        self.expiry = _DateBox(s.get("expiry")); f.addRow("Expiry", self.expiry)
        self.cost = QDoubleSpinBox(); self.cost.setRange(0, 1e9); self.cost.setValue(float(s.get("cost") or 0))
        f.addRow("Cost per year", self.cost)
        self.notes = QTextEdit(s.get("notes") or ""); self.notes.setMaximumHeight(60)
        f.addRow("Notes", self.notes)
        f.addRow(QLabel(f"<small style='color:{GREY}'>🔒 Passwords are not saved here - keep them in a password "
                        f"manager (e.g. Bitwarden). 'Open portal' opens the site, you sign in yourself.</small>"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        v = {k: e.text().strip() for k, e in self.w.items()}
        v.update(kind=self.kind.currentText(), seats=self.seats.value(), start=self.start.iso(),
                 expiry=self.expiry.iso(), cost=self.cost.value(), notes=self.notes.toPlainText().strip())
        return v


class SoftwareTab(QWidget):
    def __init__(self, ask_ai=None, run_bg=None):
        super().__init__()
        from tools import inventory as I
        self.I, self.ask_ai, self.run_bg = I, ask_ai, run_bg
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        for text, fn in (("➕ Add licence", self.add), ("✏ Edit", self.edit), ("🌐 Open portal", self.portal),
                         ("📥 Import portal export (CSV/Excel)", self.import_export),
                         ("☁ Count installs (Intune)", self.count), ("🗑 Delete", self.delete)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.table = _table(["Software", "Type", "Seats", "Given", "Installed", "Expiry", "Days left", "Cost/yr", "Portal"])
        self.table.itemSelectionChanged.connect(self.show_item)
        self.table.doubleClicked.connect(lambda *_: self.edit())
        split.addWidget(self.table)
        self.view = QTextBrowser(); self.view.setOpenExternalLinks(True)
        split.addWidget(self.view)
        split.setSizes([850, 450])
        v.addWidget(split, 1)
        self.refresh()

    def _sel(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def refresh(self):
        rows = self.I.software_list()
        t = self.table
        t.setRowCount(len(rows))
        for i, s in enumerate(rows):
            d = s["days_left"]
            col = RED if d is not None and d < 30 else ("#f08c00" if d is not None and d < 60 else None)
            over = s["seats"] and (s["used"] > s["seats"] or s["installed"] > s["seats"])
            t.setItem(i, 0, _item(s["name"], GOLD)); t.item(i, 0).setData(Qt.UserRole, s["id"])
            t.setItem(i, 1, _item(s["kind"]))
            t.setItem(i, 2, _item(s["seats"] or "-"))
            t.setItem(i, 3, _item(s["used"], RED if over else None))
            t.setItem(i, 4, _item(s["installed"] or "-", RED if over else None))
            t.setItem(i, 5, _item(s["expiry"] or "-", col))
            t.setItem(i, 6, _item("" if d is None else ("EXPIRED" if d < 0 else d), col))
            t.setItem(i, 7, _item(f"{s['cost']:,.0f} {s['currency']}" if s["cost"] else ""))
            t.setItem(i, 8, _item(s["portal"] or ""))

    def show_item(self):
        sid = self._sel()
        s = self.I.get_software(sid) if sid else None
        if not s:
            return
        us = self.I.software_users(sid)
        h = [f"<h3>{esc(s['name'])}</h3><p>{esc(s['kind'])} · {esc(s['vendor'])} · ref {esc(s['reference'] or '-')}<br>"
             f"Seats {s['seats'] or '-'} · start {esc(s['start'] or '-')} · <b>expiry {esc(s['expiry'] or '-')}</b><br>"
             + (f"Portal: <a href='{esc(s['portal'])}'>{esc(s['portal'])}</a> · account {esc(s['account'])}<br>" if s["portal"] else "")
             + (f"Renewal contact: {esc(s['contact'])}<br>" if s["contact"] else "")
             + f"Installed on {s['installed']} PCs (Intune)</p>",
             f"<h4>👥 Given to ({len(us)})</h4>" + ("<br>".join(f"{esc(u['user'])} – {esc(u['tag'] or '')} "
                                                               f"{esc(u['computer'] or '')} since {esc(u['given'])}"
                                                               for u in us) or "-")]
        if s["notes"]:
            h.append(f"<p><i>{esc(s['notes'])}</i></p>")
        self.view.setHtml("".join(h))

    def add(self):
        d = SoftwareDialog(self)
        if d.exec() and d.values()["name"]:
            self.I.add_software(**d.values())
            self.refresh()

    def edit(self):
        sid = self._sel()
        if sid:
            d = SoftwareDialog(self, self.I.get_software(sid))
            if d.exec():
                self.I.update_software(sid, **d.values())
                self.refresh(); self.show_item()

    def delete(self):
        sid = self._sel()
        if sid and QMessageBox.question(self, "Delete", "Delete this licence (and who has it)?") == QMessageBox.Yes:
            self.I.delete_software(sid)
            self.refresh(); self.view.clear()

    def portal(self):
        sid = self._sel()
        s = self.I.get_software(sid) if sid else None
        if s and s["portal"]:
            webbrowser.open(s["portal"] if s["portal"].startswith("http") else "https://" + s["portal"])
            if s["account"]:
                QApplication_clip(s["account"])
        else:
            QMessageBox.information(self, "Portal", "Edit the licence and type the portal website first.")

    def import_export(self):
        """Licence list exported from the vendor portal: columns like Product / Seats / Expiry / End date."""
        p, _ = QFileDialog.getOpenFileName(self, "Licence export from the portal", "", "Excel / CSV (*.xlsx *.csv)")
        if not p:
            return
        try:
            n = import_licences(p)
            QMessageBox.information(self, "Import", f"{n} licence line(s) added / updated.")
        except Exception as e:
            QMessageBox.warning(self, "Import", str(e))
        self.refresh()

    def count(self):
        def done(r):
            if isinstance(r, Exception):
                QMessageBox.warning(self, "Intune", str(r))
            self.refresh()
        self.run_bg(self.I.count_installed, done)


def QApplication_clip(text):
    from PySide6.QtWidgets import QApplication
    QApplication.clipboard().setText(text)


def import_licences(path):
    """Generic: finds product / seats / expiry columns in a vendor export (Autodesk, Adobe, Microsoft, resellers)."""
    import csv
    from tools import inventory as I
    if path.lower().endswith(".csv"):
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            rows = list(csv.reader(f))
    else:
        from openpyxl import load_workbook
        rows = [list(r) for r in load_workbook(path, data_only=True, read_only=True).active.iter_rows(values_only=True)]
    hi = next((i for i, r in enumerate(rows[:10]) if sum(1 for c in r if c) >= 2), 0)
    head = [str(c or "").strip().lower() for c in rows[hi]]

    def col(*names):
        return next((i for i, h in enumerate(head) if any(n in h for n in names)), None)
    c_name = col("product", "offering", "software", "name", "description")
    c_seats = col("seats", "quantity", "qty", "licenses", "licences", "units")
    c_exp = col("expir", "end date", "renewal", "valid until", "term end")
    c_ref = col("contract", "agreement", "order", "subscription id", "serial")
    if c_name is None:
        raise ValueError(f"No product/name column found. Columns: {head}")
    existing = {s["name"].lower(): s for s in I.software_list()}
    n = 0
    for r in rows[hi + 1:]:
        name = str(r[c_name] or "").strip() if c_name < len(r) else ""
        if not name:
            continue
        f = {"name": name}
        if c_seats is not None and c_seats < len(r) and r[c_seats] not in (None, ""):
            try:
                f["seats"] = int(float(str(r[c_seats]).replace(",", "")))
            except ValueError:
                pass
        if c_exp is not None and c_exp < len(r) and r[c_exp]:
            f["expiry"] = I.iso(r[c_exp])
        if c_ref is not None and c_ref < len(r) and r[c_ref]:
            f["reference"] = str(r[c_ref])
        old = existing.get(name.lower())
        if old:
            I.update_software(old["id"], **f)
        else:
            I.add_software(**f)
        n += 1
    return n


# ====================================================================== ✅ joiners / leavers
class ChecklistTab(QWidget):
    def __init__(self):
        super().__init__()
        from tools import checklists as C
        self.C = C
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        for text, fn in (("➕ New joiner", lambda: self.new("joiner")), ("➖ Leaver", lambda: self.new("leaver")),
                         ("✏ Edit joiner template", lambda: self.edit_tpl("joiner")),
                         ("✏ Edit leaver template", lambda: self.edit_tpl("leaver")), ("🗑 Delete", self.delete)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        self.only_open = QCheckBox("only open"); self.only_open.setChecked(True)
        self.only_open.toggled.connect(lambda _: self.refresh())
        row.addStretch(1); row.addWidget(self.only_open)
        v.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.lists = QListWidget(); self.lists.currentRowChanged.connect(lambda _: self.show_item())
        split.addWidget(self.lists)
        right = QWidget(); rv = QVBoxLayout(right); rv.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(); self.title.setTextFormat(Qt.RichText)
        rv.addWidget(self.title)
        self.items = QListWidget(); self.items.itemChanged.connect(self.ticked)
        rv.addWidget(self.items, 1)
        split.addWidget(right)
        split.setSizes([350, 900])
        v.addWidget(split, 1)
        self.refresh()

    def refresh(self):
        cur = self._sel()
        self.lists.clear()
        for c in self.C.all_lists(self.only_open.isChecked()):
            done = sum(i["done"] for i in c["items"])
            it = QListWidgetItem(f"{'✅' if c['done'] else ('🟢' if c['kind'] == 'joiner' else '🔴')} {c['person']}  "
                                 f"({c['kind']}, {done}/{len(c['items'])})" + (f"  · {c['day']}" if c["day"] else ""))
            it.setData(Qt.UserRole, c["id"])
            self.lists.addItem(it)
            if c["id"] == cur:
                self.lists.setCurrentItem(it)

    def _sel(self):
        it = self.lists.currentItem()
        return it.data(Qt.UserRole) if it else None

    def show_item(self):
        lid = self._sel()
        c = self.C.get(lid) if lid else None
        self.items.blockSignals(True)
        self.items.clear()
        if c:
            self.title.setText(f"<h3>{esc(c['person'])} — {c['kind']}</h3>{esc(c['email'])} {esc(c['dept'])} "
                               f"{('· day ' + esc(c['day'])) if c['day'] else ''}")
            for i, x in enumerate(c["items"]):
                it = QListWidgetItem(x["text"] + (f"   ✓ {dt.datetime.fromtimestamp(x['time']):%d %b %H:%M}"
                                                  if x.get("time") else ""))
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if x["done"] else Qt.Unchecked)
                it.setData(Qt.UserRole, i)
                self.items.addItem(it)
        self.items.blockSignals(False)

    def ticked(self, it):
        lid = self._sel()
        if lid is not None:
            self.C.tick(lid, it.data(Qt.UserRole), it.checkState() == Qt.Checked)
            self.refresh(); self.show_item()

    def new(self, kind):
        person, ok = QInputDialog.getText(self, kind.title(), "Full name:")
        if not ok or not person.strip():
            return
        email, _ = QInputDialog.getText(self, kind.title(), "E-mail (optional):")
        day, _ = QInputDialog.getText(self, kind.title(), ("First" if kind == "joiner" else "Last") +
                                      " working day (optional):")
        lid = self.C.create(kind, person, email or "", "", day or "")
        self.only_open.setChecked(True)
        self.refresh()
        for i in range(self.lists.count()):
            if self.lists.item(i).data(Qt.UserRole) == lid:
                self.lists.setCurrentRow(i)

    def edit_tpl(self, kind):
        d = QDialog(self); d.setWindowTitle(f"{kind.title()} checklist template (one step per line)"); d.resize(640, 520)
        lay = QVBoxLayout(d)
        ed = QPlainTextEdit("\n".join(self.C.template(kind))); lay.addWidget(ed)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); lay.addWidget(bb)
        if d.exec():
            self.C.set_template(kind, ed.toPlainText().splitlines())

    def delete(self):
        lid = self._sel()
        if lid and QMessageBox.question(self, "Delete", "Delete this checklist?") == QMessageBox.Yes:
            self.C.delete(lid)
            self.refresh(); self.items.clear()


# ====================================================================== 📡 monitor
class MonitorTab(QWidget):
    def __init__(self, run_bg=None):
        super().__init__()
        from tools import monitor as M
        from core.config import config
        self.M, self.run_bg, self.config = M, run_bg, config
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        for text, fn in (("➕ Add device", self.add), ("🗑 Remove", self.remove), ("⏸ On / off", self.toggle),
                         ("🔄 Check now", self.check_now)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1)
        self.every = QSpinBox(); self.every.setRange(1, 60); self.every.setValue(int(config.get("monitor_minutes", 5)))
        self.every.valueChanged.connect(lambda m: config.set("monitor_minutes", m))
        row.addWidget(QLabel("check every (min)")); row.addWidget(self.every)
        v.addLayout(row)
        v.addWidget(QLabel("Examples: Firewall 192.168.1.1 (ping) · File server 192.168.1.10 port 445 (tcp) · "
                           "Site 12 router (ping its public IP) · Website metac.ae (web) · Printer 5th floor (ping)"))
        split = QSplitter(Qt.Vertical)
        self.table = _table(["", "Device", "Site", "Address", "Check", "State", "Since", "Last ms", "Uptime 30 d"])
        split.addWidget(self.table)
        self.events = QTextBrowser()
        split.addWidget(self.events)
        split.setSizes([500, 200])
        v.addWidget(split, 1)
        self.refresh()

    def _sel(self):
        r = self.table.currentRow()
        it = self.table.item(r, 1) if r >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def refresh(self):
        rows = self.M.targets()
        t = self.table
        t.setRowCount(len(rows))
        for i, x in enumerate(rows):
            col = GREEN if x["state"] == "UP" else (RED if x["state"] == "DOWN" else GREY)
            u = self.M.uptime(x["id"])
            t.setItem(i, 0, _item("●", col if x["enabled"] else GREY))
            t.setItem(i, 1, _item(x["name"] + ("" if x["enabled"] else " (off)"))); t.item(i, 1).setData(Qt.UserRole, x["id"])
            t.setItem(i, 2, _item(x["site"]))
            t.setItem(i, 3, _item(x["host"] + (f":{x['port']}" if x["kind"] == "tcp" else "")))
            t.setItem(i, 4, _item(x["kind"]))
            t.setItem(i, 5, _item(x["state"], col))
            t.setItem(i, 6, _item(dt.datetime.fromtimestamp(x["since"]).strftime("%d %b %H:%M") if x["since"] else ""))
            t.setItem(i, 7, _item(f"{x['last_ms']:.0f}" if x["last_ms"] else ""))
            t.setItem(i, 8, _item(f"{u:.2f}%" if u is not None else "", RED if u is not None and u < 99 else None))
        self.events.setHtml("<b>Recent changes</b><br>" + "<br>".join(
            f"{dt.datetime.fromtimestamp(e['time']):%d %b %H:%M} "
            f"<b style='color:{GREEN if e['state'] == 'UP' else RED}'>{e['state']}</b> {esc(e['name'])} {esc(e['site'])}"
            + (f" (was down {e['minutes']:.0f} min)" if e["state"] == "UP" and e["minutes"] else "")
            for e in self.M.events(60)))

    def add(self):
        d = QDialog(self); d.setWindowTitle("Monitor a device"); f = QFormLayout(d)
        name, host, site = QLineEdit(), QLineEdit(), QLineEdit()
        host.setPlaceholderText("IP or name, e.g. 192.168.1.1 or fileserver or metac.ae")
        kind = QComboBox(); kind.addItems(["ping", "tcp", "http"])
        port = QSpinBox(); port.setRange(0, 65535); port.setValue(443)
        imp = QCheckBox("Important (Telegram alert)"); imp.setChecked(True)
        for lab, w in (("Name *", name), ("Address *", host), ("Site / place", site), ("Check", kind),
                       ("Port (tcp)", port)):
            f.addRow(lab, w)
        f.addRow(imp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        if d.exec() and name.text().strip() and host.text().strip():
            self.M.add_target(name.text(), host.text(), kind.currentText(), port.value(), site.text(), imp.isChecked())
            self.M.start()
            self.refresh()

    def remove(self):
        tid = self._sel()
        if tid and QMessageBox.question(self, "Remove", "Stop monitoring this device?") == QMessageBox.Yes:
            self.M.delete_target(tid); self.refresh()

    def toggle(self):
        tid = self._sel()
        if tid:
            t = next(x for x in self.M.targets() if x["id"] == tid)
            self.M.set_enabled(tid, not t["enabled"]); self.refresh()

    def check_now(self):
        self.run_bg(self.M.run_once, lambda r: self.refresh())


# ====================================================================== 👷 technicians + 💰 licence prices
class TechniciansBox(QGroupBox):
    def __init__(self):
        super().__init__("👷 Technicians (tickets go to them on Telegram + e-mail)")
        from core.config import config
        self.config = config
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Each technician opens your Telegram bot and presses START once. Then add him here and "
                           "choose his chat, and add his e-mail. When you assign a ticket to him, he gets it on Telegram AND by "
                           "e-mail; he replies DONE or NOT DONE and SuperAI updates the ticket and tells you."))
        self.list = QListWidget(); v.addWidget(self.list)
        r = QHBoxLayout()
        a = QPushButton("➕ Add technician"); a.clicked.connect(self.add)
        d = QPushButton("🗑 Remove"); d.clicked.connect(self.remove)
        r.addWidget(a); r.addWidget(d); r.addStretch(1)
        v.addLayout(r)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for t in self.config.get("technicians") or []:
            self.list.addItem(f"{t['name']}  ·  {t.get('email') or '-'}  ·  Telegram: "
                              f"{'linked' if t.get('telegram') else 'not linked'}")

    def add(self):
        name, ok = QInputDialog.getText(self, "Technician", "Name (as you type it in 'assign to'):")
        if not ok or not name.strip():
            return
        email, _ = QInputDialog.getText(self, "Technician", "E-mail (optional):")
        pend = self.config.get("telegram_pending") or {}
        chat = ""
        if pend:
            options = ["(no Telegram)"] + [f"{v} ({k})" for k, v in pend.items()]
            choice, ok = QInputDialog.getItem(self, "Technician", "His Telegram (people who pressed START on your "
                                                                  "bot):", options, 0, False)
            if ok and not choice.startswith("("):
                chat = choice.rsplit("(", 1)[1].rstrip(")")
        else:
            QMessageBox.information(self, "Technician", "Nobody else has pressed START on your bot yet - add him now "
                                                        "and link Telegram later (remove + add again).")
        techs = [t for t in self.config.get("technicians") or [] if t["name"].lower() != name.strip().lower()]
        techs.append({"name": name.strip(), "email": (email or "").strip(), "telegram": chat})
        self.config.set("technicians", techs)
        self.refresh()

    def remove(self):
        i = self.list.currentRow()
        techs = list(self.config.get("technicians") or [])
        if 0 <= i < len(techs):
            techs.pop(i)
            self.config.set("technicians", techs)
            self.refresh()


class LicencePricesDialog(QDialog):
    """Price per user per month for each Microsoft 365 licence (to show the money)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from core.config import config
        from tools import m365
        self.config = config
        self.setWindowTitle("💰 Microsoft 365 licence prices (per user per month)")
        self.resize(560, 500)
        f = QFormLayout(self)
        self.cur = QLineEdit(config.get("license_currency") or "AED"); f.addRow("Currency", self.cur)
        self.boxes = {}
        prices = config.get("license_prices") or {}
        try:
            skus = m365.licenses()
        except Exception as e:
            skus = []
            f.addRow(QLabel(f"(Sign in to Microsoft 365 first: {e})"))
        for s in skus:
            b = QDoubleSpinBox(); b.setRange(0, 100000); b.setDecimals(2); b.setValue(float(prices.get(s["SKU"], 0)))
            self.boxes[s["SKU"]] = b
            f.addRow(f"{s['Licence']} ({s['Unused']} unused)", b)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save); bb.rejected.connect(self.reject); f.addRow(bb)

    def save(self):
        p = dict(self.config.get("license_prices") or {})
        p.update({k: b.value() for k, b in self.boxes.items()})
        self.config.set("license_prices", p)
        self.config.set("license_currency", self.cur.text().strip() or "AED")
        self.accept()


# ====================================================================== ✍ signature + 🖨 A4 form
class SignaturePad(QWidget):
    """Sign with the mouse, touchpad, touch screen or pen."""
    def __init__(self):
        super().__init__()
        self.setMinimumSize(520, 180)
        self.img = QImage(520, 180, QImage.Format_ARGB32)
        self.img.fill(QColor("white"))
        self.last = None
        self.empty = True
        self.setStyleSheet("background:white;border:1px solid #999")

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawImage(0, 0, self.img)
        p.setPen(QPen(QColor("#bbbbbb"), 1, Qt.DashLine))
        p.drawLine(20, 150, 500, 150)
        p.end()

    def mousePressEvent(self, e):
        self.last = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if self.last is None:
            return
        pt = e.position().toPoint()
        p = QPainter(self.img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#0b2a6b"), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(self.last, pt)
        p.end()
        self.last = pt
        self.empty = False
        self.update()

    def mouseReleaseEvent(self, e):
        self.last = None

    def clear(self):
        self.img.fill(QColor("white"))
        self.empty = True
        self.update()

    def png(self):
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        self.img.save(buf, "PNG")
        return bytes(ba)


class SignDialog(QDialog):
    def __init__(self, parent, who):
        super().__init__(parent)
        self.setWindowTitle(f"✍ Signature - {who}")
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b>{esc(who)}</b>, please sign in the white box (mouse / touch / pen):"))
        self.pad = SignaturePad()
        v.addWidget(self.pad)
        r = QHBoxLayout()
        c = QPushButton("Clear"); c.clicked.connect(self.pad.clear)
        ok = QPushButton("✔ Save signature"); ok.clicked.connect(self._ok)
        no = QPushButton("Cancel"); no.clicked.connect(self.reject)
        r.addWidget(c); r.addStretch(1); r.addWidget(no); r.addWidget(ok)
        v.addLayout(r)

    def _ok(self):
        if self.pad.empty:
            QMessageBox.information(self, "Signature", "Please sign first.")
            return
        self.accept()


class FormDialog(QDialog):
    """A4 handover / return form: preview, sign on screen, print, save PDF."""
    def __init__(self, parent, hid):
        super().__init__(parent)
        from tools import inventory as I
        self.I, self.hid = I, hid
        h = I.get_hist(hid)
        self.setWindowTitle(f"🖨 {h['action']} form {h.get('form_no') or ''}")
        self.resize(820, 900)
        v = QVBoxLayout(self)
        self.view = QTextBrowser()
        v.addWidget(self.view, 1)
        r = QHBoxLayout()
        for text, fn in (("✍ Employee signs on screen", self.sign), ("🖨 Print (A4)", self.print_),
                         ("💾 Save PDF", self.save_pdf), ("Close", self.accept)):
            b = QPushButton(text); b.clicked.connect(fn); r.addWidget(b)
        v.addLayout(r)
        v.addWidget(QLabel(f"<small style='color:{GREY}'>No on-screen signature? Print it and the employee signs "
                           f"with a pen. Every form is also saved as PDF in data\\reports\\forms.</small>"))
        self.reload()

    def reload(self):
        self.html = self.I.form_html(self.hid)
        self.view.setHtml(self.html)

    def sign(self):
        h = self.I.get_hist(self.hid)
        d = SignDialog(self, h["user"] or "Employee")
        if d.exec():
            self.I.save_signature(self.hid, d.pad.png())
            self.reload()
            self.save_pdf(silent=True)

    def _doc(self):
        doc = QTextDocument()
        doc.setHtml(self.html)
        return doc

    def _printer(self, pdf_path=None):
        from PySide6.QtPrintSupport import QPrinter
        pr = QPrinter(QPrinter.HighResolution)
        pr.setPageSize(QPageSize(QPageSize.A4))
        pr.setPageOrientation(QPageLayout.Portrait)
        pr.setPageMargins(QMarginsF(14, 12, 14, 12), QPageLayout.Millimeter)
        if pdf_path:
            pr.setOutputFormat(QPrinter.PdfFormat)
            pr.setOutputFileName(pdf_path)
        return pr

    def print_(self):
        from PySide6.QtPrintSupport import QPrintDialog
        pr = self._printer()
        dlg = QPrintDialog(pr, self)
        dlg.setWindowTitle("Print form (A4)")
        if dlg.exec():
            pr.setPageSize(QPageSize(QPageSize.A4))
            self._doc().print_(pr)
            self.save_pdf(silent=True)

    def save_pdf(self, silent=False):
        from core.config import DATA_DIR
        h = self.I.get_hist(self.hid)
        folder = os.path.join(DATA_DIR, "reports", "forms")
        os.makedirs(folder, exist_ok=True)
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in f"{h.get('form_no') or self.hid}_{h['user'] or ''}")
        path = os.path.join(folder, safe + ".pdf")
        self._doc().print_(self._printer(path))
        if not silent:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        return path
