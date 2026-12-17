"""
CONTRACTS / subscriptions tracker (du, Etisalat/e&, AMC, leased line, any renewable contract).
Warns 3 months before expiry and when expired; a Renew action moves the expiry forward and
records the renewal. Everything is shown on one tab. Data: SuperAI\\data\\contracts.db
"""
import datetime as dt
import sqlite3
import os

from core.config import DATA_DIR
from tools.registry import tool

DB = os.path.join(DATA_DIR, "contracts.db")
WARN_DAYS = 90   # ~3 months


def _db():
    con = sqlite3.connect(DB, check_same_thread=False, timeout=30)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=30000")
    except Exception:
        pass
    con.execute("""CREATE TABLE IF NOT EXISTS contract(
        id INTEGER PRIMARY KEY, provider TEXT, name TEXT, account TEXT, ctype TEXT,
        start TEXT, expiry TEXT, cost TEXT, note TEXT DEFAULT '',
        renewed_count INTEGER DEFAULT 0, last_renewed TEXT DEFAULT '', source_id TEXT, files TEXT DEFAULT '', main_account TEXT DEFAULT '', location TEXT DEFAULT '', service_no TEXT DEFAULT '')""")
    try:
        con.execute("ALTER TABLE contract ADD COLUMN source_id TEXT")
    except Exception:
        pass
    try:
        con.execute("ALTER TABLE contract ADD COLUMN files TEXT DEFAULT ''")
    except Exception:
        pass
    for _col in ("main_account", "location", "service_no"):
        try:
            con.execute(f"ALTER TABLE contract ADD COLUMN {_col} TEXT DEFAULT ''")
        except Exception:
            pass
    con.commit()
    return con


def _today():
    return dt.date.today()


def _d(s):
    try:
        return dt.date.fromisoformat((s or "").strip()[:10])
    except Exception:
        return None


def status_of(expiry):
    """Returns (status, days_left). status: No date / Active / Expiring / Expired."""
    d = _d(expiry)
    if not d:
        return "No date", None
    days = (d - _today()).days
    if days < 0:
        return "Expired", days
    if days <= WARN_DAYS:
        return "Expiring", days
    return "Active", days


ADD_FIELDS = ("provider", "name", "account", "ctype", "start", "expiry", "cost", "note",
              "main_account", "location", "service_no", "source_id", "files")


def add(provider="", name="", account="", ctype="", start="", expiry="", cost="", note="", **extra):
    f = {"provider": provider, "name": name, "account": account, "ctype": ctype, "start": start,
         "expiry": expiry, "cost": cost, "note": note}
    for k, v in extra.items():
        if k in ADD_FIELDS:
            f[k] = v
    cols = ",".join(f.keys())
    qs = ",".join("?" * len(f))
    con = _db()
    con.execute(f"INSERT INTO contract({cols}) VALUES({qs})", list(f.values()))
    con.commit(); con.close()


def update(cid, **f):
    if not f:
        return
    con = _db()
    cols = ",".join(f"{k}=?" for k in f)
    con.execute(f"UPDATE contract SET {cols} WHERE id=?", list(f.values()) + [cid])
    con.commit(); con.close()


def renew(cid, new_expiry, note=""):
    """Mark a contract renewed: move expiry forward and record it."""
    con = _db()
    row = con.execute("SELECT renewed_count,note FROM contract WHERE id=?", (cid,)).fetchone()
    rc = (row[0] if row else 0) + 1
    old_note = (row[1] if row else "") or ""
    stamp = f"[renewed {_today().isoformat()} -> {new_expiry}]"
    newnote = (old_note + " " + stamp).strip() if not note else (old_note + " " + stamp + " " + note).strip()
    con.execute("UPDATE contract SET expiry=?, renewed_count=?, last_renewed=?, note=? WHERE id=?",
                (new_expiry, rc, _today().isoformat(), newnote, cid))
    con.commit(); con.close()


def remove(cid):
    con = _db(); con.execute("DELETE FROM contract WHERE id=?", (cid,)); con.commit(); con.close()


def contracts(flt="All"):
    con = _db()
    rows = []
    for r in con.execute("SELECT id,provider,name,account,ctype,start,expiry,cost,note,renewed_count,last_renewed,source_id,files,main_account,location,service_no "
                         "FROM contract ORDER BY expiry"):
        st, days = status_of(r[6])
        rows.append({"id": r[0], "provider": r[1], "name": r[2], "account": r[3], "ctype": r[4],
                     "start": r[5], "expiry": r[6], "cost": r[7], "note": r[8],
                     "renewed_count": r[9], "last_renewed": r[10], "source_id": r[11],
                     "files": [f for f in ((r[12] or "")).split("||") if f], "main_account": r[13] or "", "location": r[14] or "", "service_no": r[15] or "", "status": st, "days": days})
    con.close()
    # sort: expired first, then expiring (soonest), then active, then no-date
    order = {"Expired": 0, "Expiring": 1, "Active": 2, "No date": 3}
    rows.sort(key=lambda x: (order.get(x["status"], 9), x["days"] if x["days"] is not None else 99999))
    if flt and flt != "All":
        if flt == "Renewed":
            rows = [r for r in rows if r["renewed_count"]]
        else:
            rows = [r for r in rows if r["status"] == flt]
    return rows


def clear_imported():
    """Delete all contracts that were auto-imported from Outlook (keeps ones you added by hand)."""
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM contract WHERE source_id IS NOT NULL").fetchone()[0]
    con.execute("DELETE FROM contract WHERE source_id IS NOT NULL")
    con.commit(); con.close()
    return n


def _seed_if_empty():
    return  # examples disabled - the list shows only real/imported contracts
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM contract").fetchone()[0]
    con.close()
    if n == 0:
        add("du", "du corporate / mobile plan", "", "Telecom", "", "", "",
            "Example - set the real start & expiry dates (Edit).")
        add("Etisalat / e&", "e& business line / internet", "", "Telecom", "", "", "",
            "Example - set the real start & expiry dates (Edit).")


# ------------------------------------------------------------------ chat / voice tools
@tool("Show telecom/other CONTRACTS that are expiring within 3 months or already expired "
      "(du, Etisalat/e&, AMC, leased line, etc.). Use for 'which contracts are expiring?'")
def contracts_due():
    due = [c for c in contracts() if c["status"] in ("Expiring", "Expired")]
    if not due:
        return "No contracts are expiring in the next 3 months. (Open IT desk > Contracts to see all.)"
    lines = ["Contracts needing attention:"]
    for c in due:
        when = c["expiry"] or "no date"
        tag = "EXPIRED" if c["status"] == "Expired" else f"expires in {c['days']} days"
        lines.append(f"- {c['provider']} {('- ' + c['name']) if c['name'] else ''} ({when}) -> {tag}")
    return "\n".join(lines)


@tool("List ALL saved contracts/subscriptions with their status (Active / Expiring / Expired / Renewed).")
def list_contracts():
    rows = contracts()
    if not rows:
        return "No contracts saved yet. Open IT desk > Contracts and add du, Etisalat, AMC etc."
    out = []
    for c in rows:
        r = f" (renewed {c['renewed_count']}x)" if c["renewed_count"] else ""
        out.append(f"[{c['status']}] {c['provider']} {c['name']} - expiry {c['expiry'] or '-'}{r}")
    return "\n".join(out)


# ================================================================== auto-import from Outlook
import re as _re

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

PROVIDERS = {
    "du": ["du.ae", "emirates integrated", "du telecom", "@du."],
    "Etisalat / e&": ["etisalat", "eand.com", "@etisalat", "e and telecom"],
}
CONTRACT_WORDS = ["contract", "agreement", "renewal", "renew", "subscription", "service order",
                  "tariff", "lease", "leased line", "amc", "annual maintenance", "valid until",
                  "valid till", "expiry", "expires", "expiration"]
EXPIRY_WORDS = ["expir", "valid until", "valid till", "valid thru", "renewal date", "renew by",
                "end date", "contract end", "due date", "term end", "valid through"]

NOISE_WORDS = ["verification code", "auto reply", "auto-reply", "out of office", "statement",
               "sim replacement", "upskilling", "anniversary", "we'd like to hear", "we would like to hear",
               "regulatory", "delay in", "introducing", "celebrate", "newsletter", "unsubscribe",
               "exclusive offer", "promotion", "survey", "feedback", "webinar", "sorry to see you go",
               "smb stock", "onecloud", "programme", "do not reply", "successfully accepted",
               "upgrade your", "special offer", "greater value for you", "alternative employment",
               "seek alternative", "resignation", "introduction for", "introduction to", "recruit",
               "job application", "your cv", "meeting invitation", "payslip"]
STRONG_CONTRACT = ["contract", "agreement", "renewal notice", "renew your contract", "renewal of",
                   "will expire", "expires on", "subscription will expire", "valid until", "valid till",
                   "amc", "annual maintenance", "maintenance contract", "domain renewal", "licence renewal",
                   "license renewal", "lpo", "contract code", "contract number"]

_DATE_RE = _re.compile(
    r"\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}")


def _parse_date(x):
    x = x.strip()
    m = _re.match(r"^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})$", x)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except Exception:
            return None
    m = _re.match(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})$", x)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        try:
            return dt.date(y, mo, d)
        except Exception:
            try:
                return dt.date(y, d, mo)
            except Exception:
                return None
    m = _re.match(r"^(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})$", x)
    if m and m.group(2)[:3].lower() in _MONTHS:
        try:
            return dt.date(int(m.group(3)), _MONTHS[m.group(2)[:3].lower()], int(m.group(1)))
        except Exception:
            return None
    m = _re.match(r"^([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})$", x)
    if m and m.group(1)[:3].lower() in _MONTHS:
        try:
            return dt.date(int(m.group(3)), _MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
        except Exception:
            return None
    return None


def _find_expiry(text):
    low = text.lower()
    best = None
    for kw in EXPIRY_WORDS:
        i = low.find(kw)
        while i != -1:
            m = _DATE_RE.search(text[i:i + 80])
            if m:
                d = _parse_date(m.group(0))
                if d and 2015 <= d.year <= 2100 and (best is None or d > best):
                    best = d
            i = low.find(kw, i + 1)
    return best


def _provider_of(text, sender):
    hay = (text + " " + (sender or "")).lower()
    for prov, keys in PROVIDERS.items():
        if any(k in hay for k in keys):
            return prov
    return ""


def _find_contract_no(text):
    def ok(x):
        return bool(x) and any(c.isdigit() for c in x)
    m = _re.search(r"contract\s*(?:code|number|no\.?|id|ref(?:erence)?)\s*[:\-#]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{4,})", text, _re.I)
    if m and ok(m.group(1)):
        return m.group(1).strip().rstrip(".")
    m = _re.search(r"\b(CONTR\d[0-9A-Z]{3,})\b", text, _re.I)
    if m:
        return m.group(1).upper()
    m = _re.search(r"\b(INV[-_][A-Za-z0-9][A-Za-z0-9\-]{3,}|INV\d[0-9A-Za-z\-]{3,})\b", text, _re.I)
    if m:
        return m.group(1).upper()
    m = _re.search(r"\bLPO\s*#?\s*([0-9]{1,7})", text, _re.I)
    if m:
        return "LPO " + m.group(1)
    m = _re.search(r"(?:account|subscription|service)\s*(?:number|no\.?|id)\s*[:\-#]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{4,})", text, _re.I)
    if m and ok(m.group(1)):
        return m.group(1).strip().rstrip(".")
    return ""


def _find_cost(text):
    m = _re.search(r"monthly fee of\s*(?:AED|Dhs?)\s*([0-9][0-9,]{1,8}(?:\.\d{1,2})?)", text, _re.I)
    if m:
        return "AED " + m.group(1).rstrip(",. ") + "/month"
    m = _re.search(r"(?:AED|Dhs?)\s*([0-9][0-9,]{2,8})", text, _re.I)
    return ("AED " + m.group(1).rstrip(",. ")) if m else "" 


def scan_outlook(days=1825, max_mails=600):
    """Read the Outlook inbox for contract/renewal e-mails (du, Etisalat/e&, AMC...) and save them.
    Best-effort: expiry dates are guessed and should be verified. Returns (new, scanned)."""
    from core.permissions import permissions
    permissions.require("email_read", "Read Outlook to import contracts")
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
    seen = {r[0] for r in con.execute("SELECT source_id FROM contract WHERE source_id IS NOT NULL")}
    have_nos = {(r[0] or "").strip().upper() for r in con.execute("SELECT account FROM contract WHERE account!=''")}
    new = scanned = 0
    for it in items:
        scanned += 1
        if scanned > max_mails:
            break
        try:
            if it.Class != 43:
                continue
            t = it.ReceivedTime
            when = dt.datetime(t.year, t.month, t.day)
            if when < cutoff:
                break
            eid = it.EntryID
            if eid in seen:
                continue
            subject = it.Subject or ""
            body = (it.Body or "")[:4000]
            text = subject + "\n" + body
            low = text.lower()
            try:
                sender = it.SenderEmailAddress or ""
            except Exception:
                sender = ""
            no = _find_contract_no(text)
            exp = _find_expiry(text)
            cost = _find_cost(text)
            if any(n in low for n in NOISE_WORDS):
                continue
            is_contract = bool(no) or any(k in low for k in STRONG_CONTRACT)
            if not is_contract or not (exp or no):
                continue
            if no and no.strip().upper() in have_nos:
                continue   # same invoice/contract number already saved
            prov = _provider_of(text, sender)
            if not prov:
                dom = sender.split("@")[-1].split(".")[0] if "@" in (sender or "") else ""
                prov = dom.title() if dom else "Contract"
            ctype = "Telecom" if prov in ("du", "Etisalat / e&") else "Other"
            is_inv = "invoice" in low
            note = "Auto-imported from Outlook (" + str(when.date()) + ")."
            note += " Invoice attached." if is_inv else " Please verify the details."
            cur = con.execute("INSERT INTO contract(provider,name,account,ctype,start,expiry,cost,note,source_id) "
                              "VALUES(?,?,?,?,?,?,?,?,?)",
                              (prov, subject[:70], no, ctype, "", exp.isoformat() if exp else "", cost, note, eid))
            cid = cur.lastrowid
            saved = _save_attachments(it, cid)
            if saved:
                con.execute("UPDATE contract SET files=? WHERE id=?", ("||".join(saved), cid))
            if no:
                have_nos.add(no.strip().upper())
            con.commit()
            new += 1
        except Exception:
            continue
    con.close()
    return new, scanned


@tool("Scan Rehan's Outlook for contract/renewal e-mails (du, Etisalat/e&, AMC, leased line) and import them into "
      "the Contracts list. Expiry dates are guessed and should be verified.",
      {"days": ("integer", "how far back to look, default ~5 years")})
def import_contracts_from_outlook(days=1825):
    new, scanned = scan_outlook(days=int(days or 1825))
    return ("Scanned " + str(scanned) + " e-mails, imported " + str(new) + " contract(s). "
            "Open IT desk > Contracts and verify the expiry dates (double-click to edit).")


# ================================================================== files (invoices / PDFs) + open email
import shutil as _shutil

FILES_DIR = os.path.join(DATA_DIR, "contracts")
os.makedirs(FILES_DIR, exist_ok=True)
DOC_EXT = (".pdf", ".doc", ".docx", ".xls", ".xlsx")


def _clean(name):
    return _re.sub(r'[\\/:*?"<>|]', "_", (name or "")).strip()[:90] or "file"


def _save_attachments(it, cid):
    """Save PDF / document attachments of an Outlook mail to data\contracts\<id>\. Returns paths."""
    out = []
    try:
        cnt = it.Attachments.Count or 0
    except Exception:
        return out
    if not cnt:
        return out
    folder = os.path.join(FILES_DIR, str(cid))
    for i in range(1, cnt + 1):
        try:
            a = it.Attachments.Item(i)
            fn = a.FileName or ""
            if fn.lower().endswith(DOC_EXT) and getattr(a, "Size", 0) > 4000:
                os.makedirs(folder, exist_ok=True)
                pth = os.path.join(folder, _clean(fn))
                a.SaveAsFile(pth)
                out.append(pth)
        except Exception:
            continue
    return out


def files_of(cid):
    con = _db()
    r = con.execute("SELECT files FROM contract WHERE id=?", (cid,)).fetchone()
    con.close()
    return [f for f in ((r[0] if r else "") or "").split("||") if f and os.path.isfile(f)]


def add_file(cid, src):
    """Attach a PDF/document the user picked to this contract (copied into SuperAI)."""
    if not (src and os.path.isfile(src)):
        return False
    folder = os.path.join(FILES_DIR, str(cid))
    os.makedirs(folder, exist_ok=True)
    dst = os.path.join(folder, _clean(os.path.basename(src)))
    try:
        _shutil.copy2(src, dst)
    except Exception:
        return False
    con = _db()
    r = con.execute("SELECT files FROM contract WHERE id=?", (cid,)).fetchone()
    cur = [f for f in ((r[0] if r else "") or "").split("||") if f]
    if dst not in cur:
        cur.append(dst)
    con.execute("UPDATE contract SET files=? WHERE id=?", ("||".join(cur), cid))
    con.commit(); con.close()
    return True


def open_file(path):
    try:
        os.startfile(path)
        return True
    except Exception:
        return False


def open_email(source_id):
    """Open the original contract e-mail in Outlook by its stored EntryID."""
    if not source_id:
        return False
    from core.permissions import permissions
    permissions.require("email_read", "Open a contract e-mail in Outlook")
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        ol = win32com.client.GetActiveObject("Outlook.Application")
    except Exception:
        ol = win32com.client.Dispatch("Outlook.Application")
    ns = ol.GetNamespace("MAPI")
    try:
        mail = ns.GetItemFromID(source_id)
        mail.Display(False)
        return True
    except Exception:
        return False
