"""
📧 Email Assistant tab for the SuperAI IT desk.

Reads Rehan's recent Gmail (IMAP) and Outlook (desktop) mail, then the local AI
tells him, for each message: how important it is, why, whether a reply is needed,
and a short suggested reply he can open as a draft (it never sends by itself).

Drop in  D:\\SuperAI\\ui\\inbox_window.py  and add it to the IT window (see Claude).
"""
import json
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QCheckBox, QSplitter, QTextBrowser, QMessageBox)

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT

IMP_COL = {"High": RED, "Medium": GOLD, "Low": GREY}


def esc(s):
    return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")


# ------------------------------------------------------------- parse mailbox text
_ENTRY = re.compile(r"^id (\S+) \| ([^|]+) \| (.*?)\n   Subject: (.*?)\n   (.*?)(?=\nid |\Z)", re.S | re.M)


def _parse(text, source):
    """Turn the check_email / outlook_inbox text block into a list of dicts."""
    out = []
    for mid, date, who, subject, preview in _ENTRY.findall(text or ""):
        who = who.replace("[UNREAD] ", "").strip()
        unread = "[UNREAD] " in text.split("id " + mid, 1)[-1][:40] if False else False  # keep simple
        out.append({"source": source, "id": mid.strip(), "date": date.strip(),
                    "from": who, "subject": subject.strip(),
                    "preview": re.sub(r"\s+", " ", preview).strip()[:300]})
    return out


# -------------------------------------------------------------------------- tab
class InboxTab(QWidget):
    def __init__(self, run_bg=None):
        super().__init__()
        self.run_bg = run_bg
        self.items = []          # parsed emails, index = row in the digest
        v = QVBoxLayout(self)

        row = QHBoxLayout()
        self.cb_gmail = QCheckBox("Gmail"); self.cb_gmail.setChecked(True)
        self.cb_outlook = QCheckBox("Outlook"); self.cb_outlook.setChecked(True)
        self.unread = QCheckBox("Unread only")
        self.days = QSpinBox(); self.days.setRange(1, 60); self.days.setValue(3)
        self.per = QSpinBox(); self.per.setRange(5, 60); self.per.setValue(20)
        go = QPushButton("🔄 Check & analyse")
        go.setStyleSheet(f"background:{GOLD};color:#111;font-weight:bold;padding:6px")
        go.clicked.connect(self.run)
        for w in (self.cb_gmail, self.cb_outlook, self.unread,
                  QLabel("last"), self.days, QLabel("days ·"), QLabel("max"), self.per, QLabel("each")):
            row.addWidget(w)
        row.addStretch(1)
        row.addWidget(go)
        v.addLayout(row)

        self.info = QLabel("Reads your recent Gmail + Outlook and tells you what matters and what to reply. "
                           "Nothing is sent automatically.")
        self.info.setStyleSheet(f"color:{GREY}")
        v.addWidget(self.info)

        split = QSplitter(Qt.Vertical)
        self.table = _table(["!", "From", "Subject", "Source", "Date", "Reply?"])
        self.table.itemSelectionChanged.connect(self.show_detail)
        split.addWidget(self.table)
        self.detail = QTextBrowser()
        split.addWidget(self.detail)
        split.setSizes([430, 300])
        v.addWidget(split, 1)

        r2 = QHBoxLayout()
        self.b_reply = QPushButton("✍ Open reply draft")
        self.b_reply.clicked.connect(self.draft_reply)
        r2.addWidget(self.b_reply); r2.addStretch(1)
        v.addLayout(r2)

    # --------------------------------------------------------------- run / fetch
    def run(self):
        self.info.setText("🔄 Reading your mailboxes…")
        days, per = self.days.value(), self.per.value()
        want_g, want_o, unread = self.cb_gmail.isChecked(), self.cb_outlook.isChecked(), self.unread.isChecked()

        def work():
            items, errors = [], []
            if want_g:
                try:
                    from tools import email_tools
                    q = "is:unread" if unread else "category:primary"
                    txt = email_tools.check_email(query=q, days=days, max_results=per)
                    items += _parse(txt, "Gmail")
                except Exception as e:
                    errors.append(f"Gmail: {e}")
            if want_o:
                try:
                    from tools import office
                    txt = office.outlook_inbox(days=days, max_results=per, unread_only=unread)
                    items += _parse(txt, "Outlook")
                except Exception as e:
                    errors.append(f"Outlook: {e}")
            analysis = self._analyse(items) if items else {}
            return items, analysis, errors

        if self.run_bg:
            self.run_bg(work, self._done)
        else:
            self._done(work())

    def _analyse(self, items):
        """Ask the local/cloud brain to rate importance + suggest a reply for each email."""
        digest = "\n".join(
            f"[{i}] ({x['source']}) From: {x['from']} | Subject: {x['subject']}\n    {x['preview']}"
            for i, x in enumerate(items))
        prompt = (
            "You are Rehan's executive assistant. Rehan is an IT Manager in Dubai. Below are his recent emails. "
            "For EACH one, decide how important it is for him and what he should reply.\n\n"
            "Return ONLY a JSON array, one object per email, no other text:\n"
            '[{"i": 0, "importance": "High|Medium|Low", "why": "short reason", '
            '"reply_needed": true/false, "suggested_reply": "a short reply he can send, or empty if none"}]\n\n'
            "Rules: newsletters/notifications/automated = Low and reply_needed false. "
            "Anything from a person asking something, a boss, a client, a vendor invoice, an interview, "
            "or needing a decision = High or Medium. Keep suggested_reply polite, short and ready to send.\n\n"
            "EMAILS:\n" + digest)
        try:
            from core.llm import main_brain
            r = main_brain().chat(
                [{"role": "system", "content": "You rate emails and draft short replies. Output JSON only."},
                 {"role": "user", "content": prompt}], temperature=0.2)
            raw = (r.get("content") or "").strip()
            raw = re.sub(r"^```(json)?|```$", "", raw, flags=re.M).strip()
            m = re.search(r"\[.*\]", raw, re.S)
            data = json.loads(m.group(0) if m else raw)
            return {int(o["i"]): o for o in data if "i" in o}
        except Exception as e:
            return {"_error": str(e)}

    def _done(self, result):
        items, analysis, errors = result
        self.items = items
        for i, x in enumerate(items):
            x["ai"] = analysis.get(i, {}) if isinstance(analysis, dict) else {}
        # sort: High, Medium, Low, then unknown
        order = {"High": 0, "Medium": 1, "Low": 2}
        self.items.sort(key=lambda x: order.get((x.get("ai") or {}).get("importance"), 3))

        t = self.table
        t.setRowCount(len(self.items))
        for i, x in enumerate(self.items):
            ai = x.get("ai") or {}
            imp = ai.get("importance", "?")
            t.setItem(i, 0, _item("●", IMP_COL.get(imp, GREY)))
            t.setItem(i, 1, _item(x["from"][:40]))
            t.setItem(i, 2, _item(x["subject"][:70]))
            t.setItem(i, 3, _item(x["source"]))
            t.setItem(i, 4, _item(x["date"]))
            t.setItem(i, 5, _item("✅ yes" if ai.get("reply_needed") else "—",
                                  GREEN if ai.get("reply_needed") else GREY))
        msg = f"{len(self.items)} emails · " + \
              f"{sum(1 for x in self.items if (x.get('ai') or {}).get('importance') == 'High')} important"
        if isinstance(analysis, dict) and analysis.get("_error"):
            msg += f"  ⚠ AI: {analysis['_error']}"
        if errors:
            msg += "  ⚠ " + "; ".join(errors)
        self.info.setText(msg)
        if self.items:
            t.selectRow(0)

    # --------------------------------------------------------------------- detail
    def _sel(self):
        r = self.table.currentRow()
        return self.items[r] if 0 <= r < len(self.items) else None

    def show_detail(self):
        x = self._sel()
        if not x:
            return
        ai = x.get("ai") or {}
        imp = ai.get("importance", "?")
        col = IMP_COL.get(imp, GREY)
        html = [f"<b style='color:{col}'>{imp} importance</b> &nbsp; · &nbsp; {esc(x['source'])} · {esc(x['date'])}<br>",
                f"<b>From:</b> {esc(x['from'])}<br><b>Subject:</b> {esc(x['subject'])}<br><br>",
                f"<i>{esc(x['preview'])}</i><br><br>"]
        if ai.get("why"):
            html.append(f"<b>🧠 Why:</b> {esc(ai['why'])}<br>")
        if ai.get("reply_needed"):
            html.append(f"<b>↩ Reply needed.</b><br>")
        if ai.get("suggested_reply"):
            html.append(f"<br><b>✍ Suggested reply:</b><br><div style='color:{TEXT}'>{esc(ai['suggested_reply'])}</div>")
        else:
            html.append("<br><span style='color:#8a90a0'>No reply suggested.</span>")
        self.detail.setHtml("".join(html))

    def draft_reply(self):
        x = self._sel()
        if not x:
            return
        reply = (x.get("ai") or {}).get("suggested_reply", "")
        if not reply:
            QMessageBox.information(self, "Reply", "No suggested reply for this email.")
            return
        if x["source"] == "Outlook":
            try:
                from tools import office
                r = office.outlook_reply_draft(x["id"], reply)
                QMessageBox.information(self, "Reply", r)
            except Exception as e:
                QMessageBox.warning(self, "Reply", f"Could not open Outlook draft: {e}")
        else:   # Gmail - copy the reply and open Gmail in the browser
            try:
                from PySide6.QtGui import QGuiApplication
                QGuiApplication.clipboard().setText(reply)
                import webbrowser
                webbrowser.open("https://mail.google.com/mail/u/0/#inbox")
                QMessageBox.information(self, "Reply",
                                       "Suggested reply copied. Gmail is opening - open the email, press Reply and paste.")
            except Exception as e:
                QMessageBox.warning(self, "Reply", f"{e}")
