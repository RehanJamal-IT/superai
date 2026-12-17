"""
IT HELPDESK - a small ticket system for Rehan (450+ users, 2 technicians, no ticket tool yet).

* Tickets in a local database (data/helpdesk.db): requester, subject, details, category, priority, status,
  assigned technician, due time (SLA), notes, solution.
* Import IT requests from the Outlook inbox (reading asks permission): category + priority are detected
  automatically, the same email never becomes two tickets.
* SLA: Critical 2 h, High 8 h, Normal 24 h, Low 3 days -> overdue tickets are shown red and reported.
* Knowledge base: every solved ticket remembers its fix; new tickets show similar solved ones.
* Monthly IT report for management: Excel (all tickets + summary sheets) and Word (summary with numbers).
"""
import datetime as dt
import os
import re
import sqlite3
import threading
import time

from core.config import config, DATA_DIR
from core.permissions import permissions
from core.runtime import runtime
from tools.registry import tool

DB = os.path.join(DATA_DIR, "helpdesk.db")
REPORTS = os.path.join(DATA_DIR, "reports")
_lock = threading.Lock()

STATUSES = ["New", "Open", "In progress", "Waiting for user", "Resolved", "Closed"]
DONE = ("Resolved", "Closed")
PRIORITIES = ["Critical", "High", "Normal", "Low"]
SLA_HOURS = {"Critical": 2, "High": 8, "Normal": 24, "Low": 72}

CATEGORIES = {
    "Security": ["phishing", "virus", "malware", "ransom", "suspicious", "hacked", "spam link", "clicked a link",
                 "scam", "compromised", "unknown login", "mfa prompt", "security alert"],
    "Password / Account": ["password", "locked", "lock out", "lockout", "login", "log in", "sign in", "signin",
                           "account", "mfa", "authenticator", "otp", "reset", "expired", "credentials"],
    "Email / Outlook": ["outlook", "email", "e-mail", "mailbox", "inbox", "calendar", "shared mailbox", "exchange",
                        "signature", "distribution list", "mail not"],
    "Microsoft 365 / Teams": ["teams", "onedrive", "sharepoint", "office 365", "microsoft 365", "m365", "license",
                              "word", "excel", "powerpoint", "office activation", "planner"],
    "Network / Internet": ["internet", "network", "wifi", "wi-fi", "wireless", "lan", "cable", "slow connection",
                           "no connection", "dns", "ip address", "switch", "router", "firewall", "fiber"],
    "VPN / Remote": ["vpn", "remote", "anydesk", "rdp", "remote desktop", "work from home", "forticlient"],
    "Printer / Scanner": ["printer", "print", "printing", "scanner", "scan", "toner", "paper jam", "plotter"],
    "Hardware": ["laptop", "desktop", "pc ", "computer", "monitor", "screen", "keyboard", "mouse", "battery",
                 "charger", "docking", "headset", "webcam", "hard disk", "ssd", "ram", "blue screen", "bsod",
                 "not turning on", "broken"],
    "Software / Install": ["install", "software", "application", "app ", "autocad", "revit", "primavera", "sap",
                           "update", "adobe", "pdf", "license key", "crash", "not opening", "error message"],
    "Access / Permissions": ["access", "permission", "shared folder", "share drive", "folder", "drive mapping",
                             "mapped drive", "rights", "unable to open folder"],
    "Phone / Mobile": ["phone", "mobile", "iphone", "android", "sim", "extension", "ip phone", "whatsapp"],
    "New user / Leaver": ["new joiner", "new employee", "new user", "onboarding", "joining", "leaver",
                          "resigned", "offboarding", "last working day", "create account", "disable account"],
}
# Claude fix 2026-10-20: "everyone" removed (every "Hi everyone" e-mail became Critical); "manager", "director",
# "today" removed from HIGH (normal words in signatures/approvals); "request" removed from LOW.
CRITICAL_WORDS = ["server down", "system down", "all users", "whole office", "entire office", "everyone is affected",
                  "nobody can", "no one can", "outage", "not working for all", "ransom", "clicked a link",
                  "data loss", "cannot work at all", "site down"]
HIGH_WORDS = ["urgent", "asap", "immediately", "critical", "cannot work", "can't work", "unable to work",
              "not working", "locked", "blocked", "ceo", "deadline"]
LOW_WORDS = ["when possible", "no rush", "suggestion", "would like", "new monitor", "headset",
             "whenever", "not urgent"]


# Claude fix 2026-10-20: match WHOLE words only ("lan" no longer matches "planning", "ram" no longer "program",
# "word" no longer "password"). Simple endings are allowed: print -> printer / printing, lock -> locked.
_RX = {}


def _has(word, text):
    rx = _RX.get(word)
    if rx is None:
        rx = _RX[word] = re.compile(r"(?<![a-z0-9])" + re.escape(word.strip()) + r"(?:s|es|ed|ing|er|ers)?(?![a-z0-9])")
    return rx.search(text) is not None


def _problem_only(details):
    """The employee app adds the PC information (Computer / CPU / RAM / IP ...) under the problem text.
    Those words made almost every app ticket 'Hardware', so only the user's own words are used to classify."""
    d = details or ""
    m = re.search(r"\n\s*(Computer|Make / model|Serial / service tag|Windows|CPU|RAM|IP address)\s*:", d)
    return d[:m.start()] if m else d
NOT_IT = ["unsubscribe", "newsletter", "webinar", "invoice", "quotation", "promotion", "offer", "linkedin",
          "noreply", "no-reply", "do not reply", "mailer-daemon"]


# ------------------------------------------------------------------ database
def _db():
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB, check_same_thread=False)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, updated REAL,
        requester TEXT, email TEXT, dept TEXT, subject TEXT, details TEXT, category TEXT, priority TEXT,
        status TEXT, assigned TEXT, due REAL, solution TEXT DEFAULT '', source TEXT, source_id TEXT UNIQUE,
        closed REAL, device TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER, time REAL,
        author TEXT, text TEXT);
    CREATE INDEX IF NOT EXISTS idx_t_status ON tickets(status);
    """)
    have = {r[1] for r in con.execute("PRAGMA table_info(tickets)")}
    for col, typ in NEW_COLS:                 # v2: employee app / email tickets
        if col not in have:
            con.execute(f"ALTER TABLE tickets ADD COLUMN {col} {typ}")
    return con


def _q(sql, args=(), one=False, commit=False):
    with _lock:
        con = _db()
        cur = con.execute(sql, args)
        rows = cur.fetchall() if not commit else cur.lastrowid
        if commit:
            con.commit()
        con.close()
    if commit:
        return rows
    return (rows[0] if rows else None) if one else rows


NEW_COLS = [("advice", "TEXT DEFAULT ''"), ("files", "TEXT DEFAULT ''"), ("phone", "TEXT DEFAULT ''"),
            ("location", "TEXT DEFAULT ''"), ("acked", "INTEGER DEFAULT 0"), ("gps", "TEXT DEFAULT ''"),
            ("place", "TEXT DEFAULT ''"), ("csat", "INTEGER DEFAULT 0"), ("parent", "INTEGER DEFAULT 0")]
COLS = ["id", "created", "updated", "requester", "email", "dept", "subject", "details", "category", "priority",
        "status", "assigned", "due", "solution", "source", "source_id", "closed", "device"] + [c for c, _ in NEW_COLS]


def _row(r):
    return dict(zip(COLS, r)) if r else None


# ------------------------------------------------------------------ smart detection
def _cat_score(cat, t):
    return sum(_has(w, t) for w in CATEGORIES.get(cat, [])) * (2 if cat == "Security" else 1)


def classify(subject, details=""):
    t = " " + f"{subject} {_problem_only(details)}".lower() + " "
    best, score = "Other", 0
    for cat in CATEGORIES:
        s = _cat_score(cat, t)
        if s > score:
            best, score = cat, s
    if any(_has(w, t) for w in CRITICAL_WORDS) or best == "Security" and score >= 2:
        prio = "Critical"
    elif any(_has(w, t) for w in HIGH_WORDS):
        prio = "High"
    elif any(_has(w, t) for w in LOW_WORDS):
        prio = "Low"
    else:
        prio = "Normal"
    return best, prio, score


def looks_like_it_request(sender, subject, body):
    t = f"{sender} {subject} {body[:1500]}".lower()
    if any(w in t for w in NOT_IT):
        return False
    _, _, score = classify(subject, body[:1500])
    help_words = ["please", "issue", "problem", "not working", "help", "support", "error", "unable", "can't",
                  "cannot", "request", "kindly", "fix", "need"]
    return score >= 1 and any(w in t for w in help_words)


def _weekend_days():
    """Days the SLA clock is paused. Python weekday numbers: Mon=0 ... Sat=5, Sun=6.
    Default Saturday + Sunday (UAE weekend). Change in config.json: "helpdesk_weekend_days": [6]  (only Sunday)."""
    try:
        days = config.get("helpdesk_weekend_days")
        return {int(d) for d in (days if days is not None else [5, 6])}
    except Exception:
        return {5, 6}


def _due(created, prio):
    """Claude fix 2026-10-20: the SLA clock no longer runs on weekend days, so a ticket from Thursday evening
    is not 'overdue' on Saturday. Critical tickets (2 h) still count every hour."""
    hours = SLA_HOURS.get(prio, 24)
    off = _weekend_days()
    if prio == "Critical" or not off or len(off) >= 7:
        return created + hours * 3600
    t = dt.datetime.fromtimestamp(created)
    left = hours * 3600.0
    while left > 0:
        nxt = dt.datetime.combine(t.date() + dt.timedelta(days=1), dt.time())
        if t.weekday() in off:
            t = nxt
            continue
        step = (nxt - t).total_seconds()
        if step >= left:
            t += dt.timedelta(seconds=left)
            left = 0
        else:
            left -= step
            t = nxt
    return t.timestamp()


# ------------------------------------------------------------------ actions
def create(subject, details="", requester="", email="", dept="", priority="", category="", assigned="",
           source="manual", source_id=None, device="", created=None, phone="", location=""):
    cat, prio, score = classify(subject, details)
    # Claude fix 2026-10-20: the employee app often sends 'Hardware' for everything (internet, passwords ...).
    # If the user's own words clearly point to another category and NOT to the chosen one, use the detected one.
    if category and category != cat and score >= 1:
        t = " " + f"{subject} {_problem_only(details)}".lower() + " "
        if _cat_score(category, t) == 0:
            category = cat
    category = category or cat
    priority = priority if priority in PRIORITIES else prio
    now = created or time.time()
    try:
        return _q("INSERT INTO tickets(created,updated,requester,email,dept,subject,details,category,priority,status,"
                  "assigned,due,source,source_id,device,phone,location) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (now, time.time(), requester, email, dept, subject, details, category, priority, "New",
                   assigned, _due(now, priority), source, source_id, device, phone, location), commit=True)
    except sqlite3.IntegrityError:
        return None                              # this email is already a ticket


def get(tid):
    return _row(_q("SELECT * FROM tickets WHERE id=?", (int(tid),), one=True))


def notes(tid):
    return _q("SELECT time,author,text FROM notes WHERE ticket_id=? ORDER BY time", (int(tid),))


def add_note(tid, text, author=None):
    _q("INSERT INTO notes(ticket_id,time,author,text) VALUES(?,?,?,?)",
       (int(tid), time.time(), author or config.get("user_name", "Rehan"), text), commit=True)
    _q("UPDATE tickets SET updated=? WHERE id=?", (time.time(), int(tid)), commit=True)


def update(tid, **fields):
    t = get(tid)
    if not t:
        raise ValueError(f"No ticket #{tid}")
    allowed = {k: v for k, v in fields.items() if k in COLS and k not in ("id", "created") and v not in (None, "")}
    if "acked" in fields and fields["acked"] in (0, False):
        allowed["acked"] = 0
    if "priority" in allowed:
        allowed["due"] = _due(t["created"], allowed["priority"])
    if allowed.get("status") in DONE and not t["closed"]:
        allowed["closed"] = time.time()
    if allowed.get("status") and allowed["status"] not in DONE:
        allowed["closed"] = None
    allowed["updated"] = time.time()
    sets = ", ".join(f"{k}=?" for k in allowed)
    _q(f"UPDATE tickets SET {sets} WHERE id=?", tuple(allowed.values()) + (int(tid),), commit=True)
    if allowed.get("status") in DONE and (allowed.get("solution") or t["solution"]):
        _learn(get(tid))
    return get(tid)


def technicians():
    """[{name, email, telegram}] from IT desk > Connections."""
    return list(config.get("technicians") or [])


def notify_assigned(tid):
    """New technician on a ticket -> Telegram message to him (if he started the bot). Returns how it was sent."""
    t = get(tid)
    if not t or not t["assigned"]:
        return ""
    # Claude fix 2026-10-20: match full name, first name or e-mail; and WARN when nobody matches
    # (before, "Level 1" / "Level 2" silently notified nobody).
    who = t["assigned"].strip().lower()
    techs = technicians()
    tech = (next((x for x in techs if (x.get("name") or "").strip().lower() == who), None)
            or next((x for x in techs if (x.get("email") or "").strip().lower() == who), None)
            or next((x for x in techs if (x.get("name") or "").strip().lower().split(" ")[:1] == [who]), None))
    if not tech:
        names = ", ".join(x.get("name", "") for x in techs) or "none yet"
        msg = (f"⚠️ Ticket #{t['id']}: '{t['assigned']}' is not a technician in IT desk > Connections "
               f"(technicians: {names}). Nobody was notified.")
        add_note(tid, msg, "SuperAI")
        try:
            runtime.emit("alert", msg)
        except Exception:
            pass
        return ""
    text = (f"🎫 Ticket #{t['id']} assigned to you [{t['priority']}]\n{t['subject']}\n"
            f"User: {t['requester'] or '-'} {t.get('phone') or ''} {t['email'] or ''}\n"
            + (f"Where: {t.get('place') or t.get('location')}\n" if (t.get('place') or t.get('location')) else "")
            + f"Due: {_fmt_t(t['due'])}\n\n{(t['details'] or '')[:700]}"
            + (f"\n\nSuperAI advice:\n{t['advice'][:1200]}" if t.get("advice") else ""))
    sent = ""
    if tech.get("telegram"):
        from tools import notify
        notify.send_chat(tech["telegram"], text)
        add_note(tid, f"Sent to {tech['name']} on Telegram.", "SuperAI")
        sent = "telegram"
    if tech.get("email"):
        try:
            from tools.office import outlook_send
            from core.config import config as _cfg
            me = _cfg.get("helpdesk_own_email") or _cfg.get("email_address") or ""
            subj = f"[Ticket #{t['id']}] {t['subject'][:80]}"
            body = text + "\n\nWhen finished, REPLY to this e-mail with DONE and what you did. " \
                          "If it is still open, reply NOT DONE and why."
            outlook_send(tech["email"], subj, body, send_now=True, cc=me)
            add_note(tid, f"E-mailed to {tech['name']} ({tech['email']}).", "SuperAI")
            sent = (sent + "+email").strip("+")
        except Exception as e:
            add_note(tid, f"Could not e-mail {tech['name']}: {e}", "SuperAI")
    return sent


def _learn(t):
    """Solved ticket -> SuperAI's long-term memory (so the same problem is solved faster next time)."""
    try:
        from memory.db import memory
        memory.add_knowledge(f"IT fix: {t['category']}: {t['subject']}",
                             f"Problem: {t['subject']}\n{(t['details'] or '')[:800]}\nSolution: {t['solution']}",
                             source=f"helpdesk ticket #{t['id']}", embed=False)
    except Exception:
        pass


def search(status="open", text="", category="", priority="", limit=500):
    sql, args = "SELECT * FROM tickets WHERE 1=1", []
    if status == "open":
        sql += f" AND status NOT IN ({','.join('?' * len(DONE))})"
        args += list(DONE)
    elif status == "overdue":
        sql += f" AND status NOT IN ({','.join('?' * len(DONE))}) AND due<?"
        args += list(DONE) + [time.time()]
    elif status and status != "all":
        sql += " AND status=?"
        args.append(status)
    if category:
        sql += " AND category=?"
        args.append(category)
    if priority:
        sql += " AND priority=?"
        args.append(priority)
    if text:
        sql += " AND (subject LIKE ? OR details LIKE ? OR requester LIKE ? OR email LIKE ? OR solution LIKE ?)"
        args += [f"%{text}%"] * 5
    sql += (" ORDER BY CASE priority WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 WHEN 'Normal' THEN 2 ELSE 3 END,"
            " due LIMIT ?")
    args.append(int(limit))
    return [_row(r) for r in _q(sql, tuple(args))]


def counts():
    """Number of tickets per filter tab: open, overdue, every status, all."""
    c = {"open": len(search("open", limit=100000)), "overdue": len(search("overdue", limit=100000)),
         "all": len(search("all", limit=100000))}
    for s in STATUSES:
        c[s] = len(search(s, limit=100000))
    return c


def similar(tid, limit=5):
    """Solved tickets with the most words in common (simple, fast, works offline)."""
    t = get(tid)
    if not t:
        return []
    words = {w for w in re.findall(r"[a-z]{4,}", f"{t['subject']} {t['details'] or ''}".lower())}
    words -= {"please", "kindly", "regards", "thanks", "thank", "dear", "team", "issue", "problem", "help",
              "with", "from", "that", "this", "have", "will", "there"}
    if not words:
        return []
    rows = [_row(r) for r in _q("SELECT * FROM tickets WHERE status IN ('Resolved','Closed') AND solution<>'' "
                                "AND id<>?", (t["id"],))]
    scored = []
    for r in rows:
        rw = set(re.findall(r"[a-z]{4,}", f"{r['subject']} {r['details'] or ''}".lower()))
        s = len(words & rw) + (2 if r["category"] == t["category"] else 0)
        if s >= 3:
            scored.append((s, r))
    return [r for s, r in sorted(scored, key=lambda x: -x[0])[:limit]]


def stats(start=None, end=None):
    start = start or (time.time() - 30 * 86400)
    end = end or time.time()
    rows = [_row(r) for r in _q("SELECT * FROM tickets WHERE created BETWEEN ? AND ?", (start, end))]
    closed = [r for r in rows if r["closed"]]
    res_h = [(r["closed"] - r["created"]) / 3600 for r in closed]
    in_sla = [r for r in closed if r["closed"] <= r["due"]]
    by = lambda key: sorted(((k, sum(1 for r in rows if (r[key] or "-") == k)) for k in {r[key] or "-" for r in rows}),
                            key=lambda x: -x[1])
    open_now = search("open")
    rated = [r["csat"] for r in rows if r.get("csat")]
    return {"csat": sum(rated) / len(rated) if rated else None, "csat_n": len(rated), "total": len(rows), "closed": len(closed), "open_now": len(open_now),
            "overdue_now": sum(1 for r in open_now if r["due"] < time.time()),
            "avg_hours": sum(res_h) / len(res_h) if res_h else None,
            "sla_pct": len(in_sla) / len(closed) * 100 if closed else None,
            "by_category": by("category"), "by_priority": by("priority"), "by_status": by("status"),
            "top_requesters": by("requester")[:10], "by_assigned": by("assigned"), "rows": rows}


def _fmt_t(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%d %b %H:%M") if ts else "-"


def _due_txt(t):
    if t["status"] in DONE:
        return "done"
    mins = (t["due"] - time.time()) / 60
    if mins < 0:
        return f"OVERDUE {int(-mins // 60)}h{int(-mins % 60):02d}"
    return f"{int(mins // 60)}h{int(mins % 60):02d} left"


# ------------------------------------------------------------------ Outlook import
BULK_WORDS = ("noreply", "no-reply", "donotreply", "do-not-reply", "newsletter", "marketing", "replyto@",
              "unsubscribe", "view this email in your browser", "manage your preferences")
OWN_TEMPLATE = ("] resolved:", "] received:", "] received -", "automatic reply", "auto reply")


def _norm_subject(s):
    """'RE: [Ticket #22] Resolved: Printer' -> 'resolved: printer' (for duplicate checks)."""
    s = (s or "").lower()
    s = re.sub(r"\[(?:ticket|tkt)\s*#\s*\d+\]", " ", s)
    s = re.sub(r"^(?:\s*(?:re|fw|fwd|aw)\s*:\s*)+", "", s.strip())
    return re.sub(r"\s+", " ", s).strip()


def _own_addresses():
    """Every address that can be 'us' - their CC copies of our own mails must never become tickets."""
    return {a.strip().lower() for a in (config.get("email_address"), config.get("helpdesk_own_email"),
                                        config.get("helpdesk_own_email2")) if a}


def _is_noise_email(subject, addr, body, own):
    """True for mails that must NOT become a new ticket: our own copies / templates, replies to existing
    tickets (the inbox scan handles those), and bulk marketing mail."""
    low_s = (subject or "").lower()
    if addr and addr.lower() in own:
        return "own"
    if re.search(r"\[(?:ticket|tkt)\s*#\s*\d+\]", low_s, re.I):
        return "ticket-reply"
    if any(w in low_s for w in OWN_TEMPLATE):
        return "template"
    low_a = (addr or "").lower()
    low_b = (body or "")[:2000].lower()
    if any(w in low_a for w in BULK_WORDS) or any(w in low_b for w in BULK_WORDS):
        return "bulk"
    return ""


def import_outlook(days=3, max_items=200):
    """Turn IT request emails in the Outlook inbox into tickets. Returns (new, skipped)."""
    permissions.require("email_read", f"Read Outlook inbox (last {days} days) to create helpdesk tickets")
    from tools.office import _outlook, _plain_dt
    ol = _outlook("Read Outlook mail for helpdesk tickets")
    inbox = ol.GetNamespace("MAPI").GetDefaultFolder(6)
    items = inbox.Items
    items.Sort("[ReceivedTime]", True)
    cutoff = dt.datetime.now() - dt.timedelta(days=int(days or 3))
    own = _own_addresses()
    # subjects already in the helpdesk (last 60 days) - never create the same request twice
    known = {_norm_subject(r["subject"]) for r in search("all", limit=5000)
             if r["created"] and r["created"] > time.time() - 60 * 86400}
    new, skipped, seen = 0, 0, 0
    for it in items:
        try:
            if it.Class != 43:
                continue
            t = _plain_dt(it.ReceivedTime)
            if t < cutoff:
                break
            seen += 1
            if seen > max_items:
                break
            sender = it.SenderName or ""
            addr = ""
            try:
                addr = it.SenderEmailAddress or ""
                if addr.startswith("/O="):                     # Exchange internal address
                    addr = it.Sender.GetExchangeUser().PrimarySmtpAddress
            except Exception:
                pass
            subject = it.Subject or "(no subject)"
            body = (it.Body or "")[:4000]
            if _is_noise_email(subject, addr, body, own):
                skipped += 1
                continue
            if _norm_subject(subject) in known:          # already a ticket (e.g. imported before)
                skipped += 1
                continue
            if not looks_like_it_request(f"{sender} {addr}", subject, body):
                skipped += 1
                continue
            known.add(_norm_subject(subject))
            tid = create(subject, body.strip(), requester=sender, email=addr, source="outlook",
                         source_id=it.EntryID, created=t.timestamp())
            if tid:
                new += 1
        except Exception:
            continue
    return new, skipped


# ------------------------------------------------------------------ monthly report (Excel + Word)
def make_report(month=""):
    """month 'YYYY-MM' (default: this month). Returns (xlsx_path, docx_path, stats)."""
    today = dt.date.today()
    if month:
        y, m = map(int, month.split("-")[:2])
    else:
        y, m = today.year, today.month
    start = dt.datetime(y, m, 1)
    end = dt.datetime(y + (m == 12), m % 12 + 1, 1)
    st = stats(start.timestamp(), end.timestamp())
    os.makedirs(REPORTS, exist_ok=True)
    label = start.strftime("%B %Y")
    base = os.path.join(REPORTS, f"IT_Report_{start:%Y-%m}")
    # ---- Excel
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1F3A5F")
    ws.append([f"IT Helpdesk Report - {label}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    kpis = [("Tickets received", st["total"]), ("Tickets closed", st["closed"]),
            ("Open now", st["open_now"]), ("Overdue now", st["overdue_now"]),
            ("Average resolution (hours)", round(st["avg_hours"], 1) if st["avg_hours"] is not None else "-"),
            ("Closed within SLA (%)", round(st["sla_pct"]) if st["sla_pct"] is not None else "-"),
            ("User satisfaction (1-5)", f"{st['csat']:.1f} ({st['csat_n']} ratings)" if st.get("csat") else "-")]
    try:
        from tools import monitor
        for t in monitor.targets():
            u = monitor.uptime(t["id"], 31)
            if u is not None and t["important"]:
                kpis.append((f"Uptime {t['name']} (%)", round(u, 2)))
    except Exception:
        pass
    try:
        from tools import inventory
        inv = inventory.summary()
        kpis.append(("IT assets (active)", inv["total"]))
        kpis.append(("Assets old / to replace", sum(v["old"] for _, v in inv["by_type"])))
    except Exception:
        pass
    for k, v in kpis:
        ws.append([k, v])
    for title, key in (("By category", "by_category"), ("By priority", "by_priority"),
                       ("By technician", "by_assigned"), ("Top requesters", "top_requesters")):
        ws.append([])
        ws.append([title, "Tickets"])
        for c in ws[ws.max_row]:
            c.font, c.fill = head, fill
        for k, v in st[key]:
            ws.append([k, v])
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 14
    t2 = wb.create_sheet("Tickets")
    cols = ["ID", "Created", "Requester", "Email", "Subject", "Category", "Priority", "Status", "Assigned",
            "Due", "Closed", "Hours to close", "In SLA", "Solution"]
    t2.append(cols)
    for c in t2[1]:
        c.font, c.fill = head, fill
    for r in st["rows"]:
        hours = round((r["closed"] - r["created"]) / 3600, 1) if r["closed"] else None
        t2.append([r["id"], dt.datetime.fromtimestamp(r["created"]), r["requester"], r["email"], r["subject"],
                   r["category"], r["priority"], r["status"], r["assigned"], dt.datetime.fromtimestamp(r["due"]),
                   dt.datetime.fromtimestamp(r["closed"]) if r["closed"] else None, hours,
                   ("Yes" if r["closed"] <= r["due"] else "No") if r["closed"] else "-", r["solution"]])
    for col, w in zip("ABCDEFGHIJKLMN", (6, 17, 22, 26, 48, 22, 10, 16, 14, 17, 17, 12, 8, 50)):
        t2.column_dimensions[col].width = w
    for row in t2.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=c.column_letter in ("E", "N"))
            if c.column_letter in ("B", "J", "K") and c.value:
                c.number_format = "dd-mmm-yy hh:mm"
    t2.freeze_panes = "A2"
    t2.auto_filter.ref = t2.dimensions
    xlsx = base + ".xlsx"
    wb.save(xlsx)
    # ---- Word
    from docx import Document
    doc = Document()
    doc.add_heading(f"IT Department - Monthly Report ({label})", 0)
    doc.add_paragraph(f"Prepared by {config.get('user_full_name') or 'Rehan Jamal'}, "
                      f"{config.get('user_job_title') or 'IT Manager'} - "
                      f"{dt.date.today():%d %B %Y}")
    doc.add_heading("Key figures", 1)
    tbl = doc.add_table(rows=0, cols=2)
    tbl.style = "Light Grid Accent 1"
    for k, v in kpis:
        cells = tbl.add_row().cells
        cells[0].text, cells[1].text = k, str(v)
    doc.add_heading("Where the work came from", 1)
    for k, v in st["by_category"][:8]:
        doc.add_paragraph(f"{k}: {v} tickets", style="List Bullet")
    doc.add_heading("Highlights", 1)
    crit = [r for r in st["rows"] if r["priority"] == "Critical"]
    doc.add_paragraph(f"{len(crit)} critical incidents." + (" " + "; ".join(r["subject"][:70] for r in crit[:5])
                                                           if crit else ""))
    if st["overdue_now"]:
        doc.add_paragraph(f"{st['overdue_now']} tickets are currently past their target time.")
    doc.add_heading("Recommendations", 1)
    top = st["by_category"][0][0] if st["by_category"] else None
    if top:
        doc.add_paragraph(f"Most tickets were '{top}'. A short user guide / training or a permanent fix for this "
                          f"area would reduce the workload the most.", style="List Bullet")
    doc.add_paragraph("Continue Intune enrolment of the remaining computers (central updates, BitLocker, "
                      "faster support).", style="List Bullet")
    docx = base + ".docx"
    doc.save(docx)
    return xlsx, docx, st


# ------------------------------------------------------------------ daily reminder
def overdue_reminder():
    od = search("overdue")
    if not od:
        return None
    msg = f"⚠️🎫 {len(od)} helpdesk ticket(s) overdue: " + "; ".join(f"#{t['id']} {t['subject'][:40]}" for t in od[:5])
    runtime.emit("alert", msg)
    try:
        from tools import notify
        notify.send(msg)
    except Exception:
        pass
    return msg


# ------------------------------------------------------------------ AI tools
def _line(t):
    return (f"#{t['id']} [{t['priority']}] {t['status']} | {t['category']} | {t['subject'][:80]} | "
            f"{t['requester'] or '-'} | {_due_txt(t)}" + (f" | {t['assigned']}" if t["assigned"] else ""))


@tool("Create a HELPDESK TICKET (category, priority and due time are set automatically if not given).",
      {"subject": ("string", "short problem title"), "details": ("string", "description"),
       "requester": ("string", "user name"), "email": ("string", "user email"),
       "priority": ("string", "Critical/High/Normal/Low (optional)"), "assigned": ("string", "technician (optional)"),
       "device": ("string", "computer name / asset (optional)")}, required=["subject"])
def ticket_new(subject, details="", requester="", email="", priority="", assigned="", device=""):
    tid = create(subject, details, requester, email, priority=priority, assigned=assigned, device=device)
    return "Created " + _line(get(tid))


@tool("List helpdesk tickets. status: open (default) / overdue / all / New / In progress / Waiting for user / "
      "Resolved / Closed. Optional search text, category, priority.",
      {"status": ("string", "open"), "text": ("string", "search words"), "category": ("string", ""),
       "priority": ("string", "")})
def ticket_list(status="open", text="", category="", priority=""):
    rows = search(status or "open", text, category, priority, 80)
    if not rows:
        return "No tickets found."
    return f"{len(rows)} tickets:\n" + "\n".join(_line(t) for t in rows)


@tool("Open one ticket fully: details, notes, solution and SIMILAR SOLVED tickets (how it was fixed before).",
      {"ticket_id": ("integer", "ticket number")}, required=["ticket_id"])
def ticket_view(ticket_id):
    t = get(ticket_id)
    if not t:
        return "No such ticket."
    out = [_line(t), f"Created {_fmt_t(t['created'])} | due {_fmt_t(t['due'])} | email {t['email'] or '-'}"
           + (f" | device {t['device']}" if t["device"] else ""), "Details:", (t["details"] or "-")[:3000]]
    ns = notes(ticket_id)
    if ns:
        out.append("Notes:")
        out += [f"- {_fmt_t(ts)} {a}: {txt}" for ts, a, txt in ns]
    if t["solution"]:
        out.append(f"Solution: {t['solution']}")
    if t.get("phone") or t.get("location"):
        out.append(f"Phone: {t.get('phone') or '-'} | location: {t.get('location') or '-'}")
    if t.get("place"):
        out.append(f"Sent from (phone GPS): {t['place']} | {t.get('gps')}")
    if t.get("files"):
        out.append(f"Files from the user: {t['files']}")
    if t.get("advice"):
        out.append(f"SuperAI advice already written:\n{t['advice'][:2500]}")
    sim = similar(ticket_id)
    if sim:
        out.append("Similar tickets solved before:")
        out += [f"- #{s['id']} {s['subject'][:70]} -> {s['solution'][:200]}" for s in sim]
    return "\n".join(out)


@tool("Update a ticket: status, priority, assigned technician, add a note, or write the solution.",
      {"ticket_id": ("integer", "ticket number"), "status": ("string", "New/Open/In progress/Waiting for user/Resolved/Closed"),
       "priority": ("string", ""), "assigned": ("string", ""), "note": ("string", "note to add"),
       "solution": ("string", "how it was fixed")}, required=["ticket_id"])
def ticket_update(ticket_id, status="", priority="", assigned="", note="", solution=""):
    if note:
        add_note(ticket_id, note)
    t = update(ticket_id, status=status, priority=priority, assigned=assigned, solution=solution)
    return "Updated " + _line(t)


@tool("Close a ticket with its solution (the fix is remembered for similar problems later).",
      {"ticket_id": ("integer", "ticket number"), "solution": ("string", "what fixed it")},
      required=["ticket_id", "solution"])
def ticket_close(ticket_id, solution):
    return "Closed " + _line(update(ticket_id, status="Closed", solution=solution))


@tool("Create helpdesk tickets from IT request emails in the Outlook inbox (asks permission to read mail).",
      {"days": ("integer", "look back days, default 3")})
def tickets_from_outlook(days=3):
    new, skipped = import_outlook(int(days or 3))
    return f"{new} new ticket(s) created from Outlook ({skipped} non-IT emails ignored).\n" + ticket_list("open")


@tool("Helpdesk summary: open / overdue tickets, SLA %, average resolution time, busiest categories (last 30 days).")
def helpdesk_summary():
    st = stats()
    lines = [f"Last 30 days: {st['total']} tickets, {st['closed']} closed, open now {st['open_now']}, "
             f"overdue {st['overdue_now']}",
             f"Average time to close: {st['avg_hours']:.1f} h" if st["avg_hours"] is not None else "Average time to close: -",
             f"Closed within SLA: {st['sla_pct']:.0f}%" if st["sla_pct"] is not None else "SLA: -",
             "By category: " + ", ".join(f"{k} {v}" for k, v in st["by_category"][:6]),
             "Top requesters: " + ", ".join(f"{k} {v}" for k, v in st["top_requesters"][:5]),
             f"User satisfaction: {st['csat']:.1f}/5 ({st['csat_n']} ratings)" if st.get("csat") else "User satisfaction: -"]
    od = search("overdue")
    if od:
        lines.append("OVERDUE: " + "; ".join(_line(t) for t in od[:8]))
    return "\n".join(lines)


@tool("Make the MONTHLY IT REPORT for management (Excel with all tickets + summary, and a Word summary).",
      {"month": ("string", "YYYY-MM, default this month")})
def helpdesk_report(month=""):
    x, d, st = make_report(month)
    return f"Report ready:\n- Excel: {x}\n- Word: {d}\n{st['total']} tickets, {st['closed']} closed."
