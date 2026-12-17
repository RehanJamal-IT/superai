"""
Company Profiles - reads Rehan's Outlook, saves company profile / catalogue /
quotation attachments (PDF, Word, PowerPoint), sorts them into categories
(ERP, Hardware, Software, ...), and keeps a searchable list. SuperAI can also
give a reputation / review and a rating for a company.
"""
import os
import re
import sqlite3
import time
import datetime as dt

from core.config import DATA_DIR
from tools.registry import tool

DIR = os.path.join(DATA_DIR, "vendors")
os.makedirs(DIR, exist_ok=True)
DB = os.path.join(DATA_DIR, "vendors.db")

DOC_EXT = (".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xlsx")

CATEGORIES = {
    "ERP": ["erp", "sap", "oracle", "odoo", "dynamics", "business central", "netsuite", "tally",
            "sage", "epicor", "focus", "microsoft dynamics", "navision"],
    "Hardware": ["hardware", "laptop", "desktop", "workstation", "server", "printer", "scanner",
                 "cctv", "camera", "switch", "router", "firewall", "fortinet", "nas", "ups",
                 "network", "dell", "hp ", "lenovo", "cisco", "ubiquiti", "aruba", "access point"],
    "Software": ["software", "licen", "antivirus", "adobe", "autocad", "microsoft 365", "office 365",
                 "cloud", "backup", "veeam", "acronis", "application"],
    "Telecom": ["telecom", "du ", "etisalat", "e&", "internet", "leased line", "pbx", "voip", "sim"],
    "Services": ["amc", "maintenance", "support contract", "service", "consult", "manpower", "outsourc"],
}


# ------------------------------------------------------------------ db
def _db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS vendor(
        id INTEGER PRIMARY KEY, company TEXT, email TEXT, category TEXT, subject TEXT,
        received REAL, folder TEXT, files TEXT, advice TEXT DEFAULT '', rating INTEGER DEFAULT 0,
        notes TEXT DEFAULT '', source_id TEXT UNIQUE)""")
    con.commit()
    return con


def _categorise(text):
    t = (text or "").lower()
    best, hits = "Other", 0
    for cat, words in CATEGORIES.items():
        n = sum(1 for w in words if w in t)
        if n > hits:
            best, hits = cat, n
    return best


def _clean(s):
    return re.sub(r'[\\/:*?"<>|]', "_", (s or "")).strip()[:80] or "file"


# ------------------------------------------------------------------ Outlook scan
def _sender(it):
    try:
        addr = it.SenderEmailAddress or ""
        if addr.upper().startswith("/O="):
            addr = it.Sender.GetExchangeUser().PrimarySmtpAddress
    except Exception:
        addr = ""
    return (it.SenderName or "").strip(), (addr or "").strip()


def scan_outlook(days=90, max_mails=400):
    """Look through the Outlook inbox for e-mails with document attachments (profiles,
    catalogues, quotations) and save them. Returns (new, scanned)."""
    from core.permissions import permissions
    permissions.require("email_read", f"Read Outlook inbox for company profiles (last {days} days)")
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        ol = win32com.client.GetActiveObject("Outlook.Application")
    except Exception:
        ol = win32com.client.Dispatch("Outlook.Application")
    ns = ol.GetNamespace("MAPI")
    inbox = ns.GetDefaultFolder(6)
    items = inbox.Items
    items.Sort("[ReceivedTime]", True)
    cutoff = dt.datetime.now() - dt.timedelta(days=int(days))
    con = _db()
    seen = {r[0] for r in con.execute("SELECT source_id FROM vendor")}
    new = scanned = 0
    for it in items:
        scanned += 1
        if scanned > max_mails:
            break
        try:
            if it.Class != 43:
                continue
            t = it.ReceivedTime
            when = dt.datetime(t.year, t.month, t.day, t.hour, t.minute)
            if when < cutoff:
                break
            eid = it.EntryID
            if eid in seen:
                continue
            docs = []
            for i in range(1, (it.Attachments.Count or 0) + 1):
                a = it.Attachments.Item(i)
                fn = a.FileName or ""
                if fn.lower().endswith(DOC_EXT) and getattr(a, "Size", 0) > 8000:
                    docs.append(a)
            if not docs:
                continue
            name, addr = _sender(it)
            company = name or (addr.split("@")[-1].split(".")[0].title() if addr else "Unknown")
            subject = it.Subject or ""
            body = (it.Body or "")[:1500]
            cat = _categorise(subject + " " + " ".join(a.FileName for a in docs) + " " + body)
            vid_folder = os.path.join(DIR, _clean(company) + "_" + str(int(when.timestamp())))
            os.makedirs(vid_folder, exist_ok=True)
            saved = []
            for a in docs:
                p = os.path.join(vid_folder, _clean(a.FileName))
                try:
                    a.SaveAsFile(p)
                    saved.append(p)
                except Exception:
                    pass
            if not saved:
                continue
            con.execute("INSERT OR IGNORE INTO vendor(company,email,category,subject,received,folder,files,source_id)"
                        " VALUES(?,?,?,?,?,?,?,?)",
                        (company, addr, cat, subject, when.timestamp(), vid_folder, "||".join(saved), eid))
            con.commit()
            new += 1
        except Exception:
            continue
    con.close()
    return new, scanned


# ------------------------------------------------------------------ queries
def vendors(category="", text=""):
    con = _db()
    sql = "SELECT id,company,category,subject,received,files,advice,rating,email FROM vendor WHERE 1=1"
    args = []
    if category and category != "All":
        sql += " AND category=?"; args.append(category)
    if text:
        sql += " AND (company LIKE ? OR subject LIKE ? OR category LIKE ?)"
        args += [f"%{text}%"] * 3
    sql += " ORDER BY received DESC"
    rows = []
    for r in con.execute(sql, args):
        rows.append({"id": r[0], "company": r[1], "category": r[2], "subject": r[3],
                     "received": r[4], "files": [f for f in (r[5] or "").split("||") if f],
                     "advice": r[6], "rating": r[7], "email": r[8]})
    con.close()
    return rows


def get(vid):
    for v in vendors():
        if v["id"] == vid:
            return v
    return None


def set_advice(vid, advice, rating=0):
    con = _db()
    con.execute("UPDATE vendor SET advice=?, rating=? WHERE id=?", (advice, int(rating or 0), vid))
    con.commit(); con.close()


def add_manual(company, category, filepath):
    con = _db()
    con.execute("INSERT INTO vendor(company,category,received,folder,files,source_id) VALUES(?,?,?,?,?,?)",
                (company, category or "Other", time.time(), os.path.dirname(filepath), filepath,
                 "manual-" + str(int(time.time()))))
    con.commit(); con.close()


def remove(vid):
    con = _db(); con.execute("DELETE FROM vendor WHERE id=?", (vid,)); con.commit(); con.close()


def open_file(path):
    try:
        os.startfile(path)
        return True
    except Exception:
        return False


# ------------------------------------------------------------------ tools (chat / voice)
@tool("Scan Rehan's Outlook for company profiles / catalogues / quotations and save them. "
      "Use when he says 'check my email for company profiles' or 'update the vendor list'.",
      {"days": ("integer", "how far back to look, default 90")})
def scan_company_profiles(days=90):
    new, scanned = scan_outlook(days=days)
    return f"Scanned {scanned} e-mails, saved {new} new company profile(s). See IT desk > Company Profiles."


@tool("List saved company profiles, optionally by category (ERP, Hardware, Software, Telecom, Services, Other) "
      "or a search word. Use for 'show me ERP companies' or 'hardware suppliers'.",
      {"category": ("string", "ERP / Hardware / Software / Telecom / Services / Other / All"),
       "text": ("string", "optional search word")})
def list_company_profiles(category="All", text=""):
    rows = vendors(category, text)
    if not rows:
        return "No company profiles saved yet. Say 'scan my email for company profiles' first."
    out = []
    for v in rows[:40]:
        when = dt.datetime.fromtimestamp(v["received"]).strftime("%d %b %Y")
        stars = ("★" * v["rating"]) if v["rating"] else ""
        out.append(f"#{v['id']} [{v['category']}] {v['company']} - {when} - {len(v['files'])} file(s) {stars}\n"
                   f"   {v['subject'][:80]}\n   files: " + "; ".join(os.path.basename(f) for f in v["files"]))
    return "\n".join(out)


@tool("Save SuperAI's review/advice and a 1-5 rating for a saved company profile.",
      {"id": ("integer", "vendor id from list_company_profiles"), "advice": ("string", "the review text"),
       "rating": ("integer", "1-5")})
def save_company_review(id, advice, rating=0):
    set_advice(id, advice, rating)
    return f"Saved review for company #{id}."
