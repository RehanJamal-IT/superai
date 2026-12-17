"""
IT INVENTORY - every computer / laptop / phone / printer / monitor and every software licence, who has what.

* Assets: type, brand, model, serial, computer name, purchase date, warranty end, price, condition (New / Good / Old /
  Replace - from the age automatically), status (In stock / Assigned / Repair / Retired / Lost), who has it since when.
* HANDOVER: give an asset to a user (+ software) -> it leaves the stock count, the user + date + software are recorded,
  a handover form (Word, with signature lines) is made. RETURN: back to stock, condition noted, software seats freed.
* History of every asset (added, handed over, returned, repaired, retired) - "who had this laptop before?".
* Software licences: AutoCAD, Adobe/PDF, Revit, Primavera, antivirus, M365... seats, used, expiry, cost, vendor
  portal website + account name. Reminders 60 / 30 / 7 days before expiry (SuperAI + Telegram).
  Passwords are NOT stored here (keep them in a password manager) - use 'Open portal', sign in yourself, export the
  licence list (CSV / Excel) and import it, or type the expiry.
* Intune import: fills / updates computers automatically (name, serial, model, user, OS, RAM, disk, last seen) and
  counts installed software (AutoCAD on 23 PCs but 20 seats -> warning).
* Excel import of your existing list, Excel export of everything.
"""
import datetime as dt
import json
import os
import re
import sqlite3
import threading
import time

from core.config import config, DATA_DIR
from core.runtime import runtime
from tools.registry import tool

DB = os.path.join(DATA_DIR, "inventory.db")
REPORTS = os.path.join(DATA_DIR, "reports")
_lock = threading.Lock()

TYPES = ["Laptop", "Desktop", "Monitor", "Mobile phone", "Tablet", "Printer", "Scanner", "Network", "Server",
         "Docking station", "Headset", "Keyboard/Mouse", "UPS", "Other"]
STATUSES = ["In stock", "Assigned", "Repair", "Retired", "Lost"]
CONDITIONS = ["New", "Good", "Old", "Replace", "Damaged"]
SW_KINDS = ["Subscription", "Perpetual", "Free", "Trial"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets(id INTEGER PRIMARY KEY AUTOINCREMENT, tag TEXT, type TEXT, brand TEXT, model TEXT,
  serial TEXT, name TEXT, purchase TEXT, warranty TEXT, price REAL, supplier TEXT, status TEXT DEFAULT 'In stock',
  user TEXT DEFAULT '', email TEXT DEFAULT '', dept TEXT DEFAULT '', location TEXT DEFAULT '', since TEXT DEFAULT '',
  condition TEXT DEFAULT '', os TEXT DEFAULT '', cpu TEXT DEFAULT '', ram TEXT DEFAULT '', disk TEXT DEFAULT '',
  notes TEXT DEFAULT '', source TEXT DEFAULT 'manual', last_seen TEXT DEFAULT '', created REAL, updated REAL);
CREATE UNIQUE INDEX IF NOT EXISTS ux_serial ON assets(serial) WHERE serial IS NOT NULL AND serial<>'';
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, asset_id INTEGER, time REAL, action TEXT,
  user TEXT, by TEXT, note TEXT, software TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS software(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, vendor TEXT, kind TEXT,
  seats INTEGER DEFAULT 0, start TEXT DEFAULT '', expiry TEXT DEFAULT '', cost REAL DEFAULT 0, currency TEXT DEFAULT 'AED',
  reference TEXT DEFAULT '', portal TEXT DEFAULT '', account TEXT DEFAULT '', contact TEXT DEFAULT '',
  notes TEXT DEFAULT '', detect TEXT DEFAULT '', installed INTEGER DEFAULT 0, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS sw_assign(id INTEGER PRIMARY KEY AUTOINCREMENT, software_id INTEGER, asset_id INTEGER,
  user TEXT, email TEXT, given TEXT, removed TEXT DEFAULT '');
"""

A_COLS = ["id", "tag", "type", "brand", "model", "serial", "name", "purchase", "warranty", "price", "supplier", "status",
          "user", "email", "dept", "location", "since", "condition", "os", "cpu", "ram", "disk", "notes", "source",
          "last_seen", "created", "updated", "emp_id", "mobile", "job", "holder_type", "company", "return_due"]
HOLDER_TYPES = ["METAC Staff", "Client", "Consultant"]
SIG_DIR = os.path.join(DATA_DIR, "signatures")
S_COLS = ["id", "name", "vendor", "kind", "seats", "start", "expiry", "cost", "currency", "reference", "portal",
          "account", "contact", "notes", "detect", "installed", "created", "updated"]


_migrated = []
MIGRATE = {"assets": [("emp_id", "TEXT DEFAULT ''"), ("mobile", "TEXT DEFAULT ''"), ("job", "TEXT DEFAULT ''"),
                      ("holder_type", "TEXT DEFAULT ''"), ("company", "TEXT DEFAULT ''"),
                      ("return_due", "TEXT DEFAULT ''")],
           "history": [("form_no", "TEXT DEFAULT ''"), ("details", "TEXT DEFAULT ''"), ("sig", "TEXT DEFAULT ''")]}


def _db():
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if not _migrated:                      # v2: employee ID / mobile / job title, printed forms + signatures
        for table, cols in MIGRATE.items():
            have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
            for c, typ in cols:
                if c not in have:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {c} {typ}")
        con.commit()
        _migrated.append(1)
    return con


def _q(sql, args=(), commit=False):
    with _lock:
        con = _db()
        try:
            cur = con.execute(sql, args)
            if commit:
                con.commit()
                return cur.lastrowid
            return [dict(r) for r in cur.fetchall()]
        finally:
            con.close()


def today():
    return dt.date.today().isoformat()


def _date(s):
    """'2024-03-01', '01/03/2024', '1-Mar-2024', Excel datetime -> date or None."""
    if not s:
        return None
    if isinstance(s, (dt.date, dt.datetime)):
        return s if isinstance(s, dt.date) and not isinstance(s, dt.datetime) else s.date()
    s = str(s).strip()[:19]
    for f in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d-%b-%Y",
              "%d %b %Y", "%b %d, %Y", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def iso(s):
    d = _date(s)
    return d.isoformat() if d else ""


# ------------------------------------------------------------------ condition from age
def age_years(a):
    d = _date(a.get("purchase"))
    return (dt.date.today() - d).days / 365.25 if d else None


def condition_of(a):
    if a.get("condition") in ("Damaged",):
        return "Damaged"
    y = age_years(a)
    if y is None:
        return a.get("condition") or "?"
    life = {"Laptop": 4, "Desktop": 5, "Mobile phone": 3, "Tablet": 3, "Monitor": 7, "Printer": 6, "Server": 5}.get(
        a.get("type"), 5)
    if y < 1:
        return "New"
    if y < life - 1:
        return "Good"
    if y < life:
        return "Old"
    return "Replace"


def warranty_left(a):
    d = _date(a.get("warranty"))
    return (d - dt.date.today()).days if d else None


# ------------------------------------------------------------------ assets
def next_tag(typ):
    pre = (config.get("inventory_prefix") or "MET") + "-" + {"Laptop": "LT", "Desktop": "PC", "Monitor": "MN",
                                                               "Mobile phone": "MB", "Tablet": "TB", "Printer": "PR",
                                                               "Server": "SV", "Network": "NW"}.get(typ, "IT")
    rows = _q("SELECT tag FROM assets WHERE tag LIKE ?", (pre + "-%",))
    nums = [int(m.group(1)) for r in rows if (m := re.search(r"-(\d+)$", r["tag"] or ""))]
    return f"{pre}-{(max(nums) + 1 if nums else 1):03d}"


def add_asset(**f):
    f = {k: v for k, v in f.items() if k in A_COLS and k not in ("id", "created", "updated")}
    f.setdefault("type", "Laptop")
    f["tag"] = (f.get("tag") or "").strip() or next_tag(f["type"])
    f["purchase"], f["warranty"] = iso(f.get("purchase")), iso(f.get("warranty"))
    f.setdefault("status", "Assigned" if f.get("user") else "In stock")
    f["created"] = f["updated"] = time.time()
    cols = ", ".join(f)
    aid = _q(f"INSERT INTO assets({cols}) VALUES({', '.join('?' * len(f))})", tuple(f.values()), commit=True)
    _hist(aid, "Added", f.get("user", ""), note=f"{f.get('type')} {f.get('brand', '')} {f.get('model', '')}".strip())
    return aid


def update_asset(aid, **f):
    f = {k: v for k, v in f.items() if k in A_COLS and k not in ("id", "created")}
    for k in ("purchase", "warranty"):
        if k in f:
            f[k] = iso(f[k])
    f["updated"] = time.time()
    _q(f"UPDATE assets SET {', '.join(k + '=?' for k in f)} WHERE id=?", tuple(f.values()) + (int(aid),), commit=True)
    return get_asset(aid)


def get_asset(aid):
    r = _q("SELECT * FROM assets WHERE id=?", (int(aid),))
    return r[0] if r else None


def find_asset(text):
    """By tag / serial / computer name / id."""
    t = str(text).strip()
    r = _q("SELECT * FROM assets WHERE lower(tag)=lower(?) OR lower(serial)=lower(?) OR lower(name)=lower(?) "
           "OR CAST(id AS TEXT)=?", (t, t, t, t))
    return r[0] if r else None


def assets(status="", typ="", text="", user=""):
    sql, args = "SELECT * FROM assets WHERE 1=1", []
    if status == "active":
        sql += " AND status NOT IN ('Retired','Lost')"
    elif status:
        sql += " AND status=?"; args.append(status)
    if typ:
        sql += " AND type=?"; args.append(typ)
    if user:
        sql += " AND (lower(user) LIKE lower(?) OR lower(email) LIKE lower(?))"; args += [f"%{user}%"] * 2
    if text:
        sql += (" AND (tag LIKE ? OR serial LIKE ? OR name LIKE ? OR model LIKE ? OR brand LIKE ? OR user LIKE ? "
                "OR email LIKE ? OR dept LIKE ? OR location LIKE ? OR notes LIKE ? OR company LIKE ? OR holder_type LIKE ?)")
        args += [f"%{text}%"] * 12
    sql += " ORDER BY type, tag"
    return _q(sql, tuple(args))


def _hist(aid, action, user="", note="", software="", details=None, form_no=""):
    return _q("INSERT INTO history(asset_id,time,action,user,by,note,software,details,form_no) VALUES(?,?,?,?,?,?,?,?,?)",
              (int(aid), time.time(), action, user, config.get("user_name", "Rehan"), note, software,
               json.dumps(details, ensure_ascii=False, default=str) if details else "", form_no), commit=True)


def get_hist(hid):
    r = _q("SELECT * FROM history WHERE id=?", (int(hid),))
    return r[0] if r else None


def last_form(aid):
    """Latest handover / return of an asset (to print again)."""
    r = _q("SELECT * FROM history WHERE asset_id=? AND action IN ('Handover','Return') ORDER BY time DESC LIMIT 1",
           (int(aid),))
    return r[0] if r else None


def _form_no(kind):
    pre = ("HO" if kind == "Handover" else "RT") + f"-{dt.date.today():%Y}-"
    n = _q("SELECT COUNT(*) AS n FROM history WHERE form_no LIKE ?", (pre + "%",))[0]["n"]
    return f"{pre}{n + 1:04d}"


def save_signature(hid, png_bytes):
    """Signature drawn on screen (mouse / touch) -> PNG, linked to the handover / return record."""
    os.makedirs(SIG_DIR, exist_ok=True)
    path = os.path.join(SIG_DIR, f"sig_{hid}_{int(time.time())}.png")
    with open(path, "wb") as f:
        f.write(png_bytes)
    _q("UPDATE history SET sig=? WHERE id=?", (path, int(hid)), commit=True)
    return path


def history(aid=None, user=None, limit=300):
    if aid:
        return _q("SELECT * FROM history WHERE asset_id=? ORDER BY time DESC", (int(aid),))
    if user:
        return _q("SELECT h.*, a.tag, a.type, a.model FROM history h JOIN assets a ON a.id=h.asset_id "
                  "WHERE lower(h.user) LIKE lower(?) ORDER BY h.time DESC", (f"%{user}%",))
    return _q("SELECT h.*, a.tag, a.type, a.model FROM history h JOIN assets a ON a.id=h.asset_id "
              "ORDER BY h.time DESC LIMIT ?", (limit,))


# ------------------------------------------------------------------ handover / return
def handover(aid, user, email="", dept="", location="", software_ids=(), note="", date=None, form=True,
             emp_id="", mobile="", job="", accessories="", return_hid=False, holder_type="METAC Staff", company="",
             return_due=""):
    """holder_type: METAC Staff / Client / Consultant. company = client / consultant company. return_due = date the
    item must come back (clients and consultants)."""
    a = get_asset(aid)
    if not a:
        raise ValueError("No such asset")
    if a["status"] == "Assigned" and a["user"] and a["user"].lower() != user.lower():
        raise ValueError(f"{a['tag']} is still with {a['user']} - press Return first.")
    if a["status"] in ("Retired", "Lost"):
        raise ValueError(f"{a['tag']} is {a['status']}.")
    date = iso(date) or today()
    update_asset(aid, status="Assigned", user=user.strip(), email=email.strip(), dept=dept.strip(),
                 location=location.strip() or a["location"], since=date, emp_id=emp_id.strip(), mobile=mobile.strip(),
                 job=job.strip(), holder_type=holder_type if holder_type in HOLDER_TYPES else "METAC Staff",
                 company=company.strip(), return_due=iso(return_due))
    names = []
    for sid in software_ids or []:
        s = get_software(sid)
        if not s:
            continue
        _q("INSERT INTO sw_assign(software_id,asset_id,user,email,given) VALUES(?,?,?,?,?)",
           (int(sid), int(aid), user, email, date), commit=True)
        names.append(s["name"])
    a2 = get_asset(aid)
    snap = {"asset": {k: a2[k] for k in A_COLS if k not in ("created", "updated")}, "condition": condition_of(a2),
            "software": names, "accessories": accessories, "date": date, "note": note}
    who = user + (f" ({holder_type}: {company})" if holder_type in ("Client", "Consultant") and company else
                  (f" ({holder_type})" if holder_type in ("Client", "Consultant") else ""))
    hid = _hist(aid, "Handover", who, note, ", ".join(names), snap, _form_no("Handover"))
    if return_hid:
        return hid
    path = handover_form(aid, "Handover", note) if form else None
    return path


def return_asset(aid, condition="", note="", date=None, form=True, accessories="", return_hid=False):
    a = get_asset(aid)
    if not a:
        raise ValueError("No such asset")
    date = iso(date) or today()
    path = handover_form(aid, "Return", note, condition) if form and a["user"] and not return_hid else None
    sw = [s["name"] for s in asset_software(aid)]
    _q("UPDATE sw_assign SET removed=? WHERE asset_id=? AND removed=''", (date, int(aid)), commit=True)
    snap = {"asset": {k: a[k] for k in A_COLS if k not in ("created", "updated")}, "condition": condition or condition_of(a),
            "software": sw, "accessories": accessories, "date": date, "note": note}
    hid = _hist(aid, "Return", a["user"], (f"condition: {condition}. " if condition else "") + note, ", ".join(sw),
                snap, _form_no("Return"))
    update_asset(aid, status="Repair" if condition == "Damaged" else "In stock", user="", email="", since="",
                 condition=condition or a["condition"], emp_id="", mobile="", job="", holder_type="", company="",
                 return_due="")
    return hid if return_hid else path


def set_status(aid, status, note=""):
    a = get_asset(aid)
    if status in ("Retired", "Lost") and a["user"]:
        return_asset(aid, note=f"{status}. {note}", form=False)
    update_asset(aid, status=status)
    _hist(aid, status, a["user"] if status not in ("Retired", "Lost") else "", note)


def asset_software(aid):
    return _q("SELECT s.*, x.given, x.id AS assign_id FROM sw_assign x JOIN software s ON s.id=x.software_id "
              "WHERE x.asset_id=? AND x.removed=''", (int(aid),))


def user_items(user):
    """Everything a person has now (for leavers)."""
    a = assets(user=user)
    a = [x for x in a if x["status"] == "Assigned"]
    sw = _q("SELECT s.name, x.given, x.user FROM sw_assign x JOIN software s ON s.id=x.software_id "
            "WHERE x.removed='' AND (lower(x.user) LIKE lower(?) OR lower(x.email)=lower(?))", (f"%{user}%", user))
    return a, sw


def handover_form(aid, kind="Handover", note="", condition=""):
    """Word form with the asset, software and signature lines."""
    from docx import Document
    from docx.shared import Pt
    a = get_asset(aid)
    sw = asset_software(aid)
    os.makedirs(REPORTS, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", f"{kind}_{a['tag']}_{a['user'] or 'user'}")[:80]
    path = os.path.join(REPORTS, f"{safe}_{today()}.docx")
    doc = Document()
    company = config.get("helpdesk_company") or "METAC"
    doc.add_heading(f"{company} - IT Equipment {kind} Form", 0)
    doc.add_paragraph(f"Date: {dt.date.today():%d %B %Y}")
    t = doc.add_table(rows=0, cols=2)
    t.style = "Light Grid Accent 1"
    for k, v in (("Employee", a["user"]), ("E-mail", a["email"]), ("Department", a["dept"]), ("Location", a["location"]),
                 ("Asset tag", a["tag"]), ("Type", a["type"]), ("Brand / model", f"{a['brand'] or ''} {a['model'] or ''}"),
                 ("Serial number", a["serial"]), ("Computer name", a["name"]),
                 ("Specs", ", ".join(x for x in (a["cpu"], a["ram"], a["disk"], a["os"]) if x)),
                 ("Condition", condition or condition_of(a)),
                 ("Software", ", ".join(s["name"] for s in sw) or "-")):
        if v:
            c = t.add_row().cells
            c[0].text, c[1].text = k, str(v)
    if note:
        doc.add_paragraph(f"Notes: {note}")
    p = doc.add_paragraph()
    p.add_run("\nThe employee confirms receiving the items above in working condition and agrees to use them for "
              "company work only, to keep them safe, and to return them on request or when leaving the company. "
              "Loss or damage must be reported to IT immediately." if kind == "Handover" else
              "\nIT confirms receiving the items above back from the employee in the condition stated.").font.size = Pt(10)
    for who in ("Employee", f"IT ({config.get('user_name', 'Rehan')} Jamal, IT Manager)"):
        doc.add_paragraph(f"\n\n{who}: ______________________________     Date: ____________")
    doc.save(path)
    return path


def _e(x):
    return (str(x) if x not in (None, "") else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def form_html(hid):
    """A4 printable form (handover or return) from a history record: header 'METAC General - IT Department',
    full employee + equipment details, software, terms, signatures (drawn signature if taken)."""
    h = get_hist(hid)
    if not h:
        raise ValueError("No such record")
    d = json.loads(h["details"] or "{}")
    a = d.get("asset") or get_asset(h["asset_id"]) or {}
    kind = h["action"]
    company = config.get("form_company") or "METAC General"
    dept_title = config.get("form_department") or "IT Department"
    title = "IT Equipment Handover Form" if kind == "Handover" else "IT Equipment Return Form"
    when = d.get("date") or dt.datetime.fromtimestamp(h["time"]).strftime("%Y-%m-%d")
    try:
        when_txt = dt.date.fromisoformat(when).strftime("%d %B %Y")
    except Exception:
        when_txt = when
    who = a.get("user") or h["user"] or ""
    specs = ", ".join(x for x in (a.get("cpu"), a.get("ram"), a.get("disk"), a.get("os")) if x)
    sig = h.get("sig") or ""
    sig_html = (f"<img src='file:///{sig.replace(os.sep, '/')}' width='230' height='80'>" if sig and os.path.exists(sig)
                else "<br><br>")
    it_name = f"{config.get('user_name', 'Rehan')} Jamal"
    css = ("body{font-family:Arial,Helvetica,sans-serif;font-size:10.5pt;color:#111}"
           "table{border-collapse:collapse;width:100%}"
           "td,th{border:1px solid #9aa4b2;padding:5px 7px;vertical-align:top}"
           "th{background:#1f3a5f;color:#fff;text-align:left}"
           ".k{background:#eef2f7;width:28%;font-weight:bold}"
           ".sec{background:#1f3a5f;color:#fff;font-weight:bold;padding:4px 7px;margin-top:10px}")

    def row(k, v):
        return f"<tr><td class='k'>{_e(k)}</td><td>{_e(v) or '&nbsp;'}</td></tr>"
    htype = a.get("holder_type") or "METAC Staff"
    outside = htype in ("Client", "Consultant")
    person = "Receiver" if outside else "Employee"
    emp = "".join(row(k, v) for k, v in (
        ("Handed over to", htype + (f" - {a.get('company')}" if outside and a.get("company") else "")),
        (f"{person} name", who), ("Company", a.get("company") if outside else "METAC General"),
        ("Staff / company ID", a.get("emp_id")), ("Job title", a.get("job")),
        ("Department / project", a.get("dept")), ("E-mail", a.get("email")), ("Mobile", a.get("mobile")),
        ("Location / site", a.get("location")),
        ("Return by", a.get("return_due") or ("-" if not outside else "on request / end of project"))))
    eq = "".join(row(k, v) for k, v in (
        ("Asset tag", a.get("tag")), ("Item type", a.get("type")),
        ("Brand / model", f"{a.get('brand') or ''} {a.get('model') or ''}".strip()),
        ("Serial number", a.get("serial")), ("Computer name", a.get("name")), ("Specifications", specs),
        ("Condition", (d.get("condition") if d.get("condition") not in (None, "", "?") else a.get("condition")) or "-"),
        ("Purchase date / warranty", f"{a.get('purchase') or '-'}  /  {a.get('warranty') or '-'}"),
        ("Accessories", d.get("accessories") or "-")))
    sw = d.get("software") or ([x for x in (h["software"] or "").split(", ") if x])
    sw_html = ("<table><tr><th>#</th><th>Software / licence</th></tr>" +
               "".join(f"<tr><td width='6%'>{i}</td><td>{_e(n)}</td></tr>" for i, n in enumerate(sw, 1)) + "</table>"
               if sw else "<p>No software licences with this item.</p>")
    outside_terms = (
        f"1. The above items are the property of METAC General and are lent to the {htype.lower()} "
        f"{('(' + a.get('company') + ') ') if a.get('company') else ''}for project work only.<br>"
        "2. The receiver will keep them safe, use them only for this project, will not install unlicensed software "
        "and will not give them to another person.<br>"
        "3. Loss, theft or damage must be reported to the METAC IT Department immediately; the receiver's company "
        "is responsible for lost or damaged items.<br>"
        f"4. All items must be returned to METAC IT {('by ' + a.get('return_due')) if a.get('return_due') else 'on request'} "
        "or at the end of the project. Company data on the device must not be copied.")
    terms = outside_terms if (outside and kind == "Handover") else (config.get("form_terms") or (
        "1. The above items are company property, given to the employee for company work only.<br>"
        "2. The employee will keep them safe and in good condition, will not install unlicensed software and will not "
        "give them to another person.<br>"
        "3. Loss, theft or damage must be reported to the IT Department immediately.<br>"
        "4. All items must be returned to IT on request or before the last working day.")
             if kind == "Handover" else
             "The IT Department confirms receiving the above items back from the employee in the condition stated. "
             "Software licences listed are removed from the employee.")
    note = d.get("note") or ""
    return f"""<html><head><meta charset='utf-8'><style>{css}</style></head><body>
<table style='border:none'><tr>
<td style='border:none;border-bottom:3px solid #d4a017;padding:0 0 6px 0'>
<span style='font-size:20pt;font-weight:bold;color:#1f3a5f'>{_e(company)}</span><br>
<span style='font-size:13pt;font-weight:bold;color:#444'>{_e(dept_title)}</span></td>
<td style='border:none;border-bottom:3px solid #d4a017;text-align:right;padding:0 0 6px 0'>
<span style='font-size:13pt;font-weight:bold'>{_e(title)}</span><br>
Form No: <b>{_e(h.get('form_no') or hid)}</b><br>Date: <b>{_e(when_txt)}</b></td></tr></table>
<p class='sec'>1. {person} details</p><table>{emp}</table>
<p class='sec'>2. Equipment details</p><table>{eq}</table>
<p class='sec'>3. Software / licences</p>{sw_html}
{f"<p><b>Notes:</b> {_e(note)}</p>" if note else ""}
<p class='sec'>4. Terms</p><p style='font-size:9.5pt'>{terms}</p>
<p class='sec'>5. Signatures</p>
<table><tr><th width='50%'>{('Received by (' if kind == 'Handover' else 'Returned by (') + (htype.lower() if outside else 'employee') + ')'}</th>
<th>{'Issued by (IT Department)' if kind == 'Handover' else 'Received by (IT Department)'}</th></tr>
<tr><td>Name: <b>{_e(who)}</b><br>Signature:<br>{sig_html}<br>Date: {_e(when_txt)}</td>
<td>Name: <b>{_e(it_name)}</b>, IT Manager<br>Signature:<br><br><br><br><br>Date: {_e(when_txt)}</td></tr></table>
<p style='font-size:8pt;color:#777;text-align:center'>{_e(company)} - {_e(dept_title)} · {_e(h.get('form_no') or '')}
 · printed {dt.datetime.now():%d %b %Y %H:%M}</p>
</body></html>"""


# ------------------------------------------------------------------ software licences
def add_software(**f):
    f = {k: v for k, v in f.items() if k in S_COLS and k not in ("id", "created", "updated", "installed")}
    f["start"], f["expiry"] = iso(f.get("start")), iso(f.get("expiry"))
    f["detect"] = f.get("detect") or f.get("name", "")
    f["kind"] = f.get("kind") or "Subscription"
    f["created"] = f["updated"] = time.time()
    return _q(f"INSERT INTO software({', '.join(f)}) VALUES({', '.join('?' * len(f))})", tuple(f.values()), commit=True)


def update_software(sid, **f):
    f = {k: v for k, v in f.items() if k in S_COLS and k not in ("id", "created")}
    for k in ("start", "expiry"):
        if k in f:
            f[k] = iso(f[k])
    f["updated"] = time.time()
    _q(f"UPDATE software SET {', '.join(k + '=?' for k in f)} WHERE id=?", tuple(f.values()) + (int(sid),), commit=True)


def delete_software(sid):
    _q("DELETE FROM sw_assign WHERE software_id=?", (int(sid),), commit=True)
    _q("DELETE FROM software WHERE id=?", (int(sid),), commit=True)


def get_software(sid):
    r = _q("SELECT * FROM software WHERE id=?", (int(sid),))
    return r[0] if r else None


def software_list():
    rows = _q("SELECT * FROM software ORDER BY name")
    used = {r["software_id"]: r["n"] for r in _q("SELECT software_id, COUNT(*) AS n FROM sw_assign WHERE removed='' "
                                                  "GROUP BY software_id")}
    for s in rows:
        s["used"] = used.get(s["id"], 0)
        d = _date(s["expiry"])
        s["days_left"] = (d - dt.date.today()).days if d else None
    return rows


def software_users(sid):
    return _q("SELECT x.*, a.tag, a.name AS computer FROM sw_assign x LEFT JOIN assets a ON a.id=x.asset_id "
              "WHERE x.software_id=? AND x.removed='' ORDER BY x.given DESC", (int(sid),))


def expiring(days=60):
    return [s for s in software_list() if s["days_left"] is not None and s["days_left"] <= days]


def expiry_reminder():
    """Daily: licences expiring in 60 / 30 / 7 days or already expired, warranties ending in 30 days."""
    msgs = []
    for s in expiring(60):
        d = s["days_left"]
        if d < 0 or d in range(0, 8) or d in (30, 60) or (d <= 30 and dt.date.today().weekday() == 0):
            msgs.append(f"📀 {s['name']}: " + (f"EXPIRED {-d} days ago" if d < 0 else f"expires in {d} days "
                                                                                     f"({s['expiry']})")
                        + (f" - {s['seats']} seats" if s["seats"] else "") + (f" - {s['portal']}" if s["portal"] else ""))
    for a in assets("active"):
        w = warranty_left(a)
        if w is not None and w in (30, 7):
            msgs.append(f"🛡 Warranty of {a['tag']} {a['model'] or ''} ({a['user'] or 'stock'}) ends in {w} days")
    for a in assets("Assigned"):
        due = _date(a.get("return_due"))
        if due:
            left = (due - dt.date.today()).days
            if left < 0 or left in (0, 1, 3, 7):
                msgs.append(f"↩ {a['tag']} {a['type']} with {a['holder_type'] or 'staff'} {a['user']}"
                            + (f" ({a['company']})" if a.get("company") else "")
                            + (f" - return OVERDUE {-left} days" if left < 0 else f" - return due in {left} days ({a['return_due']})"))
    if msgs:
        text = "⚠️ IT licences / warranty / returns:\n" + "\n".join(msgs)
        runtime.emit("alert", text)
        try:
            from tools import notify
            notify.send(text)
        except Exception:
            pass
    return msgs


# ------------------------------------------------------------------ Intune import (computers + installed software)
def _gb(b):
    return f"{round((b or 0) / 1e9)} GB" if b else ""


def import_intune():
    from tools import m365
    rows = m365.graph("/deviceManagement/managedDevices",
                      select="id,deviceName,userPrincipalName,userDisplayName,operatingSystem,osVersion,model,"
                             "manufacturer,serialNumber,enrolledDateTime,lastSyncDateTime,totalStorageSpaceInBytes,"
                             "physicalMemoryInBytes,deviceType")
    new = upd = 0
    for d in rows:
        serial = (d.get("serialNumber") or "").strip()
        if not serial or serial.lower() in ("0", "default string", "to be filled by o.e.m."):
            continue
        os_ = f"{d.get('operatingSystem', '')} {d.get('osVersion', '')}".strip()
        typ = "Mobile phone" if (d.get("operatingSystem") or "").lower() in ("android", "ios") else \
            ("Laptop" if any(w in (d.get("model") or "").lower() for w in ("book", "latitude", "thinkpad", "elite",
                                                                             "probook", "vostro", "inspiron", "zbook",
                                                                             "surface", "ideapad", "xps", "precision 5",
                                                                             "precision 7")) else "Desktop")
        info = {"name": d.get("deviceName", ""), "brand": d.get("manufacturer", ""), "model": d.get("model", ""),
                "os": os_, "disk": _gb(d.get("totalStorageSpaceInBytes")), "ram": _gb(d.get("physicalMemoryInBytes")),
                "last_seen": (d.get("lastSyncDateTime") or "")[:10], "source": "intune"}
        a = _q("SELECT * FROM assets WHERE lower(serial)=lower(?)", (serial,))
        user, email = d.get("userDisplayName") or "", d.get("userPrincipalName") or ""
        if a:
            update_asset(a[0]["id"], **{k: v for k, v in info.items() if v})
            if user and not a[0]["user"] and a[0]["status"] == "In stock":
                handover(a[0]["id"], user, email, note="found in Intune", date=(d.get("enrolledDateTime") or "")[:10],
                         form=False)
            upd += 1
        else:
            add_asset(type=typ, serial=serial, user=user, email=email, since=(d.get("enrolledDateTime") or "")[:10],
                      status="Assigned" if user else "In stock", **info)
            new += 1
    n_sw = count_installed()
    return new, upd, n_sw


def count_installed():
    """Intune 'detected apps' -> how many PCs have each licensed software (licence check)."""
    from tools import m365
    try:
        apps = m365.graph("/deviceManagement/detectedApps", select="displayName,deviceCount")
    except Exception:
        return 0
    n = 0
    for s in software_list():
        words = [w.strip().lower() for w in (s["detect"] or s["name"]).split(",") if w.strip()]
        cnt = sum(a.get("deviceCount", 0) for a in apps
                  if any(w in (a.get("displayName") or "").lower() for w in words))
        update_software(s["id"], installed=cnt)
        n += 1
    return n


# ------------------------------------------------------------------ Excel import / export
MAP = {"tag": ["tag", "asset", "asset tag", "asset no", "asset number", "it tag"],
       "type": ["type", "category", "device type", "item"], "brand": ["brand", "make", "manufacturer"],
       "model": ["model", "description"], "serial": ["serial", "serial no", "serial number", "s/n", "sn", "service tag"],
       "name": ["computer name", "hostname", "device name", "pc name", "name"],
       "purchase": ["purchase", "purchase date", "bought", "date of purchase", "invoice date"],
       "warranty": ["warranty", "warranty end", "warranty expiry", "warranty date"], "price": ["price", "cost", "amount"],
       "supplier": ["supplier", "vendor"], "user": ["user", "employee", "assigned to", "owner", "staff", "user name"],
       "email": ["email", "e-mail", "mail"], "dept": ["department", "dept", "project"],
       "location": ["location", "site", "office"], "since": ["since", "issue date", "handover date", "assigned date"],
       "status": ["status"], "condition": ["condition"], "notes": ["notes", "remarks", "comment"],
       "cpu": ["cpu", "processor"], "ram": ["ram", "memory"], "disk": ["disk", "hdd", "ssd", "storage"], "os": ["os"]}


def import_excel(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    hdr_i = next((i for i, r in enumerate(rows[:10]) if sum(1 for c in r if c) >= 2), 0)
    head = [str(c or "").strip().lower() for c in rows[hdr_i]]
    col = {}
    for field, names in MAP.items():
        for i, h in enumerate(head):
            if h in names and i not in col.values():
                col[field] = i
                break
    if "serial" not in col and "tag" not in col and "model" not in col:
        raise ValueError(f"Could not find columns like Serial / Asset tag / Model in the first rows. Found: {head}")
    new = upd = 0
    for r in rows[hdr_i + 1:]:
        f = {k: (r[i] if i < len(r) else None) for k, i in col.items()}
        f = {k: (v.isoformat() if isinstance(v, (dt.date, dt.datetime)) else str(v).strip()) for k, v in f.items()
             if v not in (None, "")}
        if not any(f.get(k) for k in ("serial", "tag", "model")):
            continue
        if "price" in f:
            try:
                f["price"] = float(re.sub(r"[^\d.]", "", f["price"]) or 0)
            except ValueError:
                f.pop("price")
        t = (f.get("type") or "").lower()
        f["type"] = next((x for x in TYPES if x.lower() in t or t in x.lower()), "Laptop" if "lap" in t or "note" in t
                         else ("Desktop" if "desk" in t or "pc" in t or "cpu" in t else (f.get("type") or "Other")))
        old = find_asset(f.get("serial") or f.get("tag") or "") if (f.get("serial") or f.get("tag")) else None
        if f.get("status") not in STATUSES:
            f.pop("status", None)
            if not old:
                f["status"] = "Assigned" if f.get("user") else "In stock"
        if old:
            if f.get("user") and not f.get("status"):
                f["status"] = "Assigned"
            update_asset(old["id"], **f)
            upd += 1
        else:
            add_asset(**f)
            new += 1
    return new, upd


def export_excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    head, fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")

    def sheet(ws, cols, rows):
        ws.append(cols)
        for c in ws[1]:
            c.font, c.fill = head, fill
        for r in rows:
            ws.append(r)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for i, c in enumerate(cols):
            ws.column_dimensions[chr(65 + i) if i < 26 else "A" + chr(39 + i)].width = max(10, min(40, len(c) + 6))
    ws = wb.active
    ws.title = "Summary"
    s = summary()
    ws.append(["IT inventory", dt.date.today().isoformat()])
    for k, v in s["by_type"]:
        ws.append([k, v["total"], f"in stock {v['stock']}", f"assigned {v['assigned']}", f"old/replace {v['old']}"])
    sheet(wb.create_sheet("Assets"), ["Tag", "Type", "Brand", "Model", "Serial", "Computer", "Status", "User", "E-mail",
                                      "Department", "Location", "Since", "Purchase", "Warranty", "Condition", "Age (y)",
                                      "Price", "OS", "CPU", "RAM", "Disk", "Notes"],
          [[a["tag"], a["type"], a["brand"], a["model"], a["serial"], a["name"], a["status"], a["user"], a["email"],
            a["dept"], a["location"], a["since"], a["purchase"], a["warranty"], condition_of(a),
            round(age_years(a), 1) if age_years(a) is not None else "", a["price"], a["os"], a["cpu"], a["ram"],
            a["disk"], a["notes"]] for a in assets()])
    sheet(wb.create_sheet("Software"), ["Software", "Vendor", "Type", "Seats", "Given", "Installed (Intune)", "Start",
                                        "Expiry", "Days left", "Cost", "Currency", "Reference", "Portal", "Account"],
          [[x["name"], x["vendor"], x["kind"], x["seats"], x["used"], x["installed"], x["start"], x["expiry"],
            x["days_left"], x["cost"], x["currency"], x["reference"], x["portal"], x["account"]] for x in software_list()])
    sheet(wb.create_sheet("History"), ["Date", "Asset", "Type", "Model", "Action", "User", "By", "Software", "Note"],
          [[dt.datetime.fromtimestamp(h["time"]).strftime("%Y-%m-%d %H:%M"), h["tag"], h["type"], h["model"],
            h["action"], h["user"], h["by"], h["software"], h["note"]] for h in history(limit=5000)])
    os.makedirs(REPORTS, exist_ok=True)
    path = os.path.join(REPORTS, f"IT_Inventory_{today()}.xlsx")
    wb.save(path)
    return path


# ------------------------------------------------------------------ summary
def summary():
    rows = assets()
    by = {}
    for a in rows:
        b = by.setdefault(a["type"] or "Other", {"total": 0, "stock": 0, "assigned": 0, "repair": 0, "retired": 0,
                                                 "old": 0, "new": 0})
        if a["status"] in ("Retired", "Lost"):
            b["retired"] += 1
            continue
        b["total"] += 1
        b["stock"] += a["status"] == "In stock"
        b["assigned"] += a["status"] == "Assigned"
        b["repair"] += a["status"] == "Repair"
        c = condition_of(a)
        b["old"] += c in ("Old", "Replace")
        b["new"] += c == "New"
    warr = [a for a in rows if a["status"] not in ("Retired", "Lost") and (warranty_left(a) or 999) <= 60]
    holders = {}
    for a in rows:
        if a["status"] == "Assigned":
            k = a.get("holder_type") or "METAC Staff"
            holders[k] = holders.get(k, 0) + 1
    overdue = [a for a in rows if a["status"] == "Assigned" and _date(a.get("return_due"))
               and _date(a.get("return_due")) < dt.date.today()]
    return {"holders": holders, "overdue_returns": overdue, "by_type": sorted(by.items(), key=lambda x: -x[1]["total"]), "total": sum(v["total"] for v in by.values()),
            "warranty_soon": warr, "expiring": expiring(60),
            "over_used": [s for s in software_list() if s["seats"] and (s["used"] > s["seats"] or s["installed"] > s["seats"])]}


# ------------------------------------------------------------------ AI tools
def _aline(a):
    return (f"{a['tag']} | {a['type']} {a['brand'] or ''} {a['model'] or ''} | SN {a['serial'] or '-'} | "
            f"{a['name'] or '-'} | {a['status']}" + (f" -> {a['user']} since {a['since']}" if a["user"] else "")
            + (f" [{a.get('holder_type')}{(': ' + a['company']) if a.get('company') else ''}"
               f"{(', return by ' + a['return_due']) if a.get('return_due') else ''}]"
               if a.get("holder_type") in ("Client", "Consultant") else "")
            + f" | {condition_of(a)}")


@tool("IT INVENTORY overview: how many laptops / desktops / phones / monitors etc., in stock vs given to users, old "
      "ones to replace, warranty ending, software licences expiring or over-used.")
def inventory_summary():
    s = summary()
    out = [f"Active assets: {s['total']}"]
    if s.get("holders"):
        out.append("Given to: " + ", ".join(f"{k} {v}" for k, v in s["holders"].items()))
    if s.get("overdue_returns"):
        out.append("RETURN OVERDUE: " + "; ".join(f"{a['tag']} {a['user']} ({a.get('company') or a.get('holder_type')}) "
                                                  f"due {a['return_due']}" for a in s["overdue_returns"]))
    for k, v in s["by_type"]:
        out.append(f"- {k}: {v['total']} (stock {v['stock']}, with users {v['assigned']}, repair {v['repair']}, "
                   f"new {v['new']}, old/replace {v['old']})")
    if s["expiring"]:
        out.append("Licences expiring (60 days): " + "; ".join(f"{x['name']} {x['expiry']} ({x['days_left']} d)"
                                                              for x in s["expiring"]))
    if s["over_used"]:
        out.append("Over-used licences: " + "; ".join(f"{x['name']} seats {x['seats']}, given {x['used']}, "
                                                      f"installed {x['installed']}" for x in s["over_used"]))
    if s["warranty_soon"]:
        out.append("Warranty ending: " + "; ".join(f"{a['tag']} {a['warranty']}" for a in s["warranty_soon"][:15]))
    return "\n".join(out)


@tool("Search the IT inventory: by tag, serial, computer name, model, user name, department. Also shows the "
      "asset's history (who had it) when one asset is found.",
      {"text": ("string", "search words or a user name"), "status": ("string", "In stock / Assigned / Repair / ''")})
def inventory_find(text="", status=""):
    rows = assets(status, text=text)
    if not rows:
        rows = assets(status, user=text)
    if not rows:
        return "Nothing found."
    out = [_aline(a) for a in rows[:60]]
    if len(rows) == 1:
        a = rows[0]
        sw = asset_software(a["id"])
        if sw:
            out.append("Software: " + ", ".join(f"{s['name']} (since {s['given']})" for s in sw))
        out.append("History:")
        out += [f"- {dt.datetime.fromtimestamp(h['time']):%Y-%m-%d} {h['action']} {h['user'] or ''} {h['note'] or ''}"
                for h in history(a["id"])[:15]]
    return "\n".join(out)


@tool("What does a PERSON have from IT (laptop, phone, software)? Use for leavers / handover questions.",
      {"user": ("string", "name or e-mail")}, required=["user"])
def inventory_user(user):
    a, sw = user_items(user)
    if not a and not sw:
        return f"{user} has no IT items recorded."
    return "\n".join([_aline(x) for x in a] + [f"Software: {s['name']} since {s['given']}" for s in sw])


@tool("Software LICENCES list: seats, given to users, installed (Intune), expiry, days left, vendor portal.")
def software_licences():
    rows = software_list()
    if not rows:
        return "No software licences recorded yet (IT desk > Software)."
    return "\n".join(f"{s['name']} | {s['kind']} | seats {s['seats'] or '-'} | given {s['used']} | installed "
                     f"{s['installed']} | expiry {s['expiry'] or '-'}" +
                     (f" ({s['days_left']} days)" if s["days_left"] is not None else "") +
                     (f" | {s['portal']}" if s["portal"] else "") for s in rows)


# ------------------------------------------------------------------ staff directory + one-time list imports
IMPORT_DIR = os.path.join(DATA_DIR, "imports")


def _people_db():
    _q("CREATE TABLE IF NOT EXISTS people(email TEXT PRIMARY KEY, name TEXT, project TEXT, licence TEXT, "
       "created TEXT, source TEXT)", commit=True)


def people(text=""):
    _people_db()
    if text:
        like = f"%{text}%"
        return _q("SELECT * FROM people WHERE name LIKE ? OR email LIKE ? OR project LIKE ? ORDER BY name",
                  (like, like, like))
    return _q("SELECT * FROM people ORDER BY name")


def import_json(path):
    """Import a prepared list (assets / software / people). Safe to run twice: nothing is added twice."""
    import hashlib
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    src = d.get("source", os.path.basename(path))
    tag = "import:" + hashlib.md5(src.encode()).hexdigest()[:8]
    done = {r["source"] for r in _q("SELECT source FROM assets WHERE source LIKE ?", (tag + "%",))}
    n_a = n_s = n_p = 0
    seen = {}
    for a in d.get("assets", []):
        key = json.dumps([a.get(k) for k in ("location", "user", "type", "model", "notes")], ensure_ascii=False)
        seen[key] = seen.get(key, 0) + 1                    # several identical copiers etc.
        s_key = f"{tag}:{hashlib.md5((key + str(seen[key])).encode()).hexdigest()[:12]}"
        if s_key in done:
            continue
        f = {k: v for k, v in a.items() if k in A_COLS and v not in (None, "")}
        f["source"] = s_key
        if f.get("user"):
            f.setdefault("since", "")
        add_asset(**f)
        n_a += 1
    have = {s["name"].lower() for s in software_list()}
    for s in d.get("software", []):
        if s["name"].lower() in have:
            continue
        add_software(**s)
        n_s += 1
    _people_db()
    for p in d.get("people", []):
        if not p.get("email"):
            continue
        _q("INSERT OR REPLACE INTO people(email,name,project,licence,created,source) VALUES(?,?,?,?,?,?)",
           (p["email"].lower(), p.get("name", ""), p.get("project", ""), p.get("licence", ""), p.get("created", ""), src),
           commit=True)
        n_p += 1
    return n_a, n_s, n_p


def import_pending():
    """data/imports/*.json are imported once (called when SuperAI starts), then moved to data/imports/done."""
    if not os.path.isdir(IMPORT_DIR):
        return []
    out = []
    for name in sorted(os.listdir(IMPORT_DIR)):
        p = os.path.join(IMPORT_DIR, name)
        if not name.lower().endswith(".json") or not os.path.isfile(p):
            continue
        try:
            r = import_json(p)
            os.makedirs(os.path.join(IMPORT_DIR, "done"), exist_ok=True)
            os.replace(p, os.path.join(IMPORT_DIR, "done", name))
            out.append(f"{name}: {r[0]} assets, {r[1]} licences/services, {r[2]} staff e-mails")
        except Exception as e:
            out.append(f"{name}: ERROR {e}")
    if out:
        runtime.emit("alert", "📥 Inventory import: " + "; ".join(out))
    return out


@tool("Find a STAFF member in the company directory (name, e-mail, project, Microsoft 365 licence).",
      {"text": ("string", "name, e-mail or project")}, required=["text"])
def staff_find(text):
    rows = people(text)[:40]
    return "\n".join(f"{p['name']} | {p['email']} | {p['project'] or '-'} | {p['licence']}" for p in rows) or "Nobody found."
