"""
CAREER: job hunter + application tracker + tailored CV / cover letter (Word files).

Sources
* Germany: Bundesagentur fuer Arbeit job search (official, free) + Arbeitnow (English-speaking jobs in Germany/EU)
* Malta, UK, Ireland, Netherlands, rest of Europe: web search on job sites (LinkedIn jobs, Reed, Totaljobs,
  JobsInMalta, KeepMePosted, StepStone, Indeed ...)

Every job gets a MATCH SCORE (0-100) against Rehan's profile: IT Manager / SysAdmin, 16+ years, Microsoft 365,
Intune, Active Directory, networking, VMware/Hyper-V, helpdesk leadership - minus points when it needs fluent German,
a university degree, or is really a developer job. SuperAI never applies by itself: it prepares the documents, he
sends them.
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import sqlite3
import threading
import time

import requests

from core.config import config, DATA_DIR
from core.runtime import runtime
from tools.registry import tool

DB = os.path.join(DATA_DIR, "career.db")
APPS_DIR = os.path.join(DATA_DIR, "applications")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128 Safari/537.36"}
_lock = threading.Lock()

DEFAULT_PROFILE = (
    "Rehan Jamal - IT Manager, Dubai (UAE). 16+ years in IT. Career: Computer Technician, Doctor Computer Shop, Lahore "
    "(Oct 2009-Jan 2016); METAC General Contracting Co. WLL (now LLC): IT Support Technician, Abu Dhabi (May 2016-May 2018), "
    "IT Support Engineer, Dubai (Jun 2018-Jan 2022, supported 250+ users alone), IT Manager / IT Administrator (Jan 2022-now, "
    "450+ users, office + multiple construction sites, team of 2 IT technicians) - promoted twice in the same company. "
    "Skills: Microsoft 365, Exchange Online, Teams, SharePoint/OneDrive, Entra ID, MFA, BitLocker, Intune (basic, partial "
    "rollout), Active Directory, Group Policy, Windows Server, LAN/WAN, DNS/DHCP, VPN, firewalls, NAS backup/DR, VMware and "
    "Hyper-V basics, helpdesk, IT asset and licence management (AutoCAD, Adobe, Bluebeam, M365), vendors and telecom (e&, du). "
    "Led the company Microsoft 365 migration. Does not write scripts himself - uses AI-assisted scripting. 2026: designed and "
    "piloting an in-house AI IT service desk + asset system (SuperAI). Education: 3-year Advanced Diploma in IT (2006-2009, "
    "Grade A), Computer Hardware and Computer Networking diplomas (EDNS Solutions, Lahore); NO bachelor's degree. ITIL "
    "Foundation v5 in progress (exam Dec 2026). Languages: English B2, Urdu native, German A1 (learning). UAE driving licence. "
    "Notice period 1 month. Open to relocation: Germany, Malta, UK, rest of Europe.")
DEFAULT_ROLES = ["IT Manager", "Systems Administrator", "IT Infrastructure Manager", "IT Operations Manager",
                 "Microsoft 365 Administrator", "IT Support Manager"]

ROLE_WORDS = {"it manager": 25, "it-manager": 25, "head of it": 22, "it lead": 20, "infrastructure manager": 22,
              "it operations": 20, "system administrator": 22, "systems administrator": 22, "sysadmin": 20,
              "systemadministrator": 22, "systemadministration": 18, "it administrator": 20, "it-administrator": 20,
              "it support manager": 20, "service desk manager": 18, "it coordinator": 14, "m365": 15,
              "microsoft 365 administrator": 22, "endpoint": 12, "infrastructure engineer": 14, "it specialist": 10,
              "it support": 8, "network administrator": 14, "it engineer": 10}
SKILL_WORDS = {"microsoft 365": 5, "office 365": 5, "m365": 5, "intune": 6, "active directory": 5, "entra": 5,
               "azure ad": 5, "azure": 3, "exchange": 4, "teams": 2, "sharepoint": 2, "windows server": 4,
               "group policy": 4, "gpo": 3, "vmware": 4, "hyper-v": 4, "network": 3, "firewall": 3, "fortinet": 3,
               "cisco": 2, "helpdesk": 3, "service desk": 3, "itil": 3, "backup": 2, "construction": 3,
               "vendor": 2, "procurement": 2, "team lead": 3, "leadership": 2, "endpoint": 3, "mdm": 3,
               "visa sponsorship": 8, "relocation": 6, "english": 3}
NEGATIVE = {r"\b(software|frontend|backend|full[- ]stack|java|\.net developer|python developer|sap consultant|"
            r"data scientist|devops engineer|developer|entwickler)\b": -25,
            r"(fließend deutsch|verhandlungssicher|sehr gute deutschkenntnisse|deutsch c1|german c1|fluent german|"
            r"german \(c1|native german|deutsch \(c1|deutschkenntnisse)": -18,
            r"(bachelor|master'?s degree|degree in computer|abgeschlossenes studium|hochschulstudium)": -6,
            r"\b(intern|internship|praktikum|werkstudent|trainee|ausbildung|junior)\b": -20}

WEB_QUERIES = {
    "Malta": ["site:jobsinmalta.com IT manager", "site:keepmeposted.com.mt IT manager OR system administrator",
              "site:linkedin.com/jobs IT manager Malta", "site:linkedin.com/jobs system administrator Malta"],
    "UK": ["site:reed.co.uk/jobs IT manager visa sponsorship", "site:totaljobs.com IT infrastructure manager",
           "site:linkedin.com/jobs IT manager United Kingdom visa sponsorship"],
    "Ireland": ["site:linkedin.com/jobs IT manager Ireland", "site:irishjobs.ie IT manager"],
    "Netherlands": ["site:linkedin.com/jobs IT manager Netherlands English", "site:linkedin.com/jobs system administrator Amsterdam"],
    "Poland": ["site:linkedin.com/jobs IT manager Poland English visa sponsorship",
               "site:nofluffjobs.com IT administrator OR sysadmin English",
               "site:justjoin.it system administrator English", "site:pracuj.pl IT manager English",
               "site:linkedin.com/jobs system administrator Warsaw Krakow English relocation"],
    "Germany": ["site:stepstone.de IT Manager English", "site:linkedin.com/jobs IT manager Germany English",
                "site:linkedin.com/jobs system administrator Germany English speaking"],
    "Europe": ["site:eurojobs.com IT manager", "site:linkedin.com/jobs IT manager Europe relocation English"],
}


# ------------------------------------------------------------------ database
def _db():
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB, check_same_thread=False, timeout=30)
    try:
        con.execute("PRAGMA journal_mode=WAL")      # readers don't block the writer
        con.execute("PRAGMA busy_timeout=30000")    # wait up to 30s instead of 'database is locked'
        con.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass
    con.executescript("""
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, country TEXT,
        source TEXT, url TEXT, posted TEXT, description TEXT, score INTEGER, reasons TEXT, status TEXT DEFAULT 'new',
        found REAL);
    CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, title TEXT,
        company TEXT, country TEXT, url TEXT, applied REAL, status TEXT, next_step TEXT, follow_up REAL,
        notes TEXT DEFAULT '', cv_path TEXT DEFAULT '', cover_path TEXT DEFAULT '', updated REAL);
    """)
    return con


def _q(sql, args=(), commit=False):
    last = None
    for attempt in range(6):                      # "database is locked" -> wait a little and try again (up to ~25 s more)
        with _lock:
            con = None
            try:
                con = _db()
                cur = con.execute(sql, args)
                res = cur.lastrowid if commit else cur.fetchall()
                if commit:
                    con.commit()
                return res
            except sqlite3.OperationalError as e:
                last = e
                if "locked" not in str(e).lower() and "busy" not in str(e).lower():
                    raise
            finally:
                if con is not None:
                    try:
                        con.rollback()
                    except Exception:
                        pass
                    con.close()
        time.sleep(1 + attempt * 1.5)
    raise last


def profile():
    return config.get("career_profile") or DEFAULT_PROFILE


def roles():
    return config.get("career_roles") or DEFAULT_ROLES


# ------------------------------------------------------------------ scoring
def score(title, text=""):
    t, full = f" {title.lower()} ", f" {title.lower()} {text.lower()} "
    s, why = 30, []
    role = max([w for k, w in ROLE_WORDS.items() if k in t] or [0])
    if role:
        s += role
        why.append("role matches")
    else:
        role_in_text = max([w for k, w in ROLE_WORDS.items() if k in full] or [0])
        s += role_in_text // 2
    skills = [k for k in SKILL_WORDS if k in full]
    s += min(30, sum(SKILL_WORDS[k] for k in skills))
    if skills:
        why.append("skills: " + ", ".join(skills[:6]))
    for rx, pts in NEGATIVE.items():
        if re.search(rx, full):
            s += pts
            why.append({-25: "developer job", -18: "needs fluent German", -6: "asks for a degree",
                        -20: "junior / intern"}.get(pts, "minus"))
    if "visa" in full or "relocation" in full:
        why.append("visa / relocation mentioned")
    return max(0, min(100, s)), "; ".join(why)


def _store(job):
    jid = hashlib.md5((job["url"] or job["title"] + job["company"]).encode()).hexdigest()[:12]
    sc, why = score(job["title"], job.get("description", ""))
    try:
        _q("INSERT INTO jobs(id,title,company,location,country,source,url,posted,description,score,reasons,found) "
           "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
           (jid, job["title"][:200], job.get("company", "")[:120], job.get("location", "")[:120], job.get("country", ""),
            job["source"], job["url"], job.get("posted", ""), job.get("description", "")[:6000], sc, why, time.time()),
           commit=True)
        return jid, sc, True
    except sqlite3.IntegrityError:
        return jid, sc, False


# ------------------------------------------------------------------ sources
def _arbeitsagentur(query, days=14, size=50):
    base = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/"
    data, err = None, None
    for path in ("pc/v6/jobs", "pc/v4/app/jobs", "pc/v4/jobs"):        # the API changes versions now and then
        try:
            r = requests.get(base + path, params={"was": query, "wo": "Deutschland", "angebotsart": 1, "size": size,
                                                  "veroeffentlichtseit": days},
                             headers={"X-API-Key": "jobboerse-jobsuche", **UA}, timeout=30)
            if r.status_code == 200:
                data = r.json()
                break
            err = f"{r.status_code}"
        except Exception as e:
            err = str(e)
    if data is None:
        raise RuntimeError(f"Arbeitsagentur not reachable ({err})")
    out = []
    for j in data.get("stellenangebote", []) or []:
        ort = j.get("arbeitsort") or {}
        ref = j.get("refnr") or j.get("referenznummer") or ""
        out.append({"title": j.get("titel") or j.get("stellenangebotsTitel") or j.get("beruf", ""),
                    "company": j.get("arbeitgeber", ""),
                    "location": ", ".join(x for x in (ort.get("ort"), ort.get("region")) if x), "country": "Germany",
                    "source": "Arbeitsagentur", "posted": j.get("aktuelleVeroeffentlichungsdatum", ""),
                    "url": j.get("externeUrl") or f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{ref}",
                    "description": j.get("beruf", "")})
    return out


def _arbeitnow(pages=3):
    out = []
    url = "https://www.arbeitnow.com/api/job-board-api"
    for _ in range(pages):
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        j = r.json()
        for x in j.get("data", []):
            desc = re.sub(r"<[^>]+>", " ", html.unescape(x.get("description", "")))
            out.append({"title": x.get("title", ""), "company": x.get("company_name", ""),
                        "location": x.get("location", "") + (" (remote)" if x.get("remote") else ""),
                        "country": "Germany/EU", "source": "Arbeitnow", "url": x.get("url", ""),
                        "posted": dt.datetime.fromtimestamp(x.get("created_at", 0)).strftime("%Y-%m-%d")
                        if x.get("created_at") else "", "description": " ".join(x.get("tags", [])) + " " + desc[:4000]})
        url = (j.get("links") or {}).get("next")
        if not url:
            break
    it = [o for o in out if re.search(r"\b(it|admin|system|infrastructure|network|m365|microsoft|support|"
                                      r"service desk|helpdesk|endpoint)\b", (o["title"] + " " + o["description"][:500]).lower())]
    return it


def _web(country, max_results=10):
    from tools.web import search
    out = []
    for q in WEB_QUERIES.get(country, []):
        try:
            from ddgs import DDGS
            with DDGS() as d:
                res = list(d.text(q, max_results=max_results, timelimit="m"))
        except Exception:
            try:
                res = search(q, max_results)
            except Exception:
                res = []
        for r in res:
            title = r.get("title", "")
            url = r.get("href") or r.get("url", "")
            if not url or any(x in url for x in ("/search", "?keywords=", "/jobs/search")) and "linkedin" in url:
                continue
            comp = ""
            m = re.search(r"\b(?:at|bei|-|\|)\s+([A-Z][\w&.,' -]{2,40})", title)
            if m:
                comp = m.group(1).strip()
            out.append({"title": re.sub(r"\s*[|-]\s*(LinkedIn|Reed|Totaljobs|Indeed).*$", "", title), "company": comp,
                        "location": country, "country": country, "source": "web: " + url.split("/")[2],
                        "url": url, "posted": "", "description": r.get("body", "")})
    return out


def run_search(countries=None, keywords=None):
    """Search all sources. Returns (new_jobs, total_seen)."""
    countries = countries or config.get("career_countries") or ["Germany", "Malta", "UK", "Europe"]
    keywords = keywords or roles()
    found = []
    if "Germany" in countries:
        for k in keywords[:4]:
            try:
                found += _arbeitsagentur(k)
            except Exception as e:
                runtime.emit("error", f"Arbeitsagentur: {e}")
        try:
            found += _arbeitnow()
        except Exception as e:
            runtime.emit("error", f"Arbeitnow: {e}")
    for c in countries:
        runtime.check_stop()
        found += _web(c)
    new = []
    for j in found:
        if not j.get("title"):
            continue
        jid, sc, is_new = _store(j)
        if is_new:
            new.append((sc, jid, j))
    new.sort(key=lambda x: -x[0])
    config.set("career_last_search", time.time())
    return new, len(found)


# ------------------------------------------------------------------ queries
JCOLS = ["id", "title", "company", "location", "country", "source", "url", "posted", "description", "score",
         "reasons", "status", "found"]


def jobs(min_score=0, status="", days=30, text="", limit=300):
    sql, a = "SELECT * FROM jobs WHERE score>=? AND found>?", [int(min_score), time.time() - int(days) * 86400]
    if status:
        sql += " AND status=?"
        a.append(status)
    else:
        sql += " AND status NOT IN ('hidden')"
    if text:
        sql += " AND (title LIKE ? OR company LIKE ? OR location LIKE ?)"
        a += [f"%{text}%"] * 3
    sql += " ORDER BY score DESC, found DESC LIMIT ?"
    a.append(int(limit))
    return [dict(zip(JCOLS, r)) for r in _q(sql, tuple(a))]


def job(jid):
    r = _q("SELECT * FROM jobs WHERE id=?", (jid,))
    return dict(zip(JCOLS, r[0])) if r else None


def set_status(jid, status):
    _q("UPDATE jobs SET status=? WHERE id=?", (status, jid), commit=True)


ACOLS = ["id", "job_id", "title", "company", "country", "url", "applied", "status", "next_step", "follow_up", "notes",
         "cv_path", "cover_path", "updated"]
APP_STATUSES = ["Preparing", "Applied", "Interview", "Second interview", "Offer", "Rejected", "No answer", "Withdrawn"]


def add_application(job_id="", title="", company="", country="", url="", status="Applied", notes=""):
    j = job(job_id) if job_id else None
    if j:
        title, company, country, url = title or j["title"], company or j["company"], country or j["country"], url or j["url"]
        set_status(job_id, "applied" if status != "Preparing" else "saved")
    now = time.time()
    return _q("INSERT INTO applications(job_id,title,company,country,url,applied,status,follow_up,notes,updated) "
              "VALUES(?,?,?,?,?,?,?,?,?,?)", (job_id, title, company, country, url, now if status != "Preparing" else None,
                                               status, now + 10 * 86400, notes, now), commit=True)


def update_application(aid, **f):
    f = {k: v for k, v in f.items() if k in ACOLS and k != "id" and v not in (None, "")}
    if f.get("status") == "Applied":
        f.setdefault("applied", time.time())
        f.setdefault("follow_up", time.time() + 10 * 86400)
    f["updated"] = time.time()
    _q(f"UPDATE applications SET {', '.join(k + '=?' for k in f)} WHERE id=?", tuple(f.values()) + (int(aid),),
       commit=True)


def applications():
    return [dict(zip(ACOLS, r)) for r in _q("SELECT * FROM applications ORDER BY updated DESC")]


def follow_ups_due():
    return [a for a in applications() if a["status"] == "Applied" and a["follow_up"] and a["follow_up"] < time.time()]


# ------------------------------------------------------------------ CV + documents
def cv_text(max_chars=12000):
    path = config.get("cv_path", "")
    if not path or not os.path.exists(path):          # fall back to the CV kept in data/career
        import glob
        found = sorted(glob.glob(os.path.join(DATA_DIR, "career", "*.docx")), key=os.path.getmtime)
        path = found[-1] if found else ""
    if not path or not os.path.exists(path):
        return ""
    if path.lower().endswith(".docx"):
        from docx import Document
        d = Document(path)
        text = "\n".join(p.text for p in d.paragraphs)
        for t in d.tables:
            for row in t.rows:
                text += "\n" + " | ".join(c.text for c in row.cells)
    elif path.lower().endswith(".pdf"):
        from pypdf import PdfReader
        text = "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
    else:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    return text[:max_chars]


def _write_docx(path, text, title_font=16):
    from docx import Document
    from docx.shared import Pt
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10.5)
    for line in text.replace("\r\n", "\n").split("\n"):
        s = line.rstrip()
        if s.startswith("# "):
            h = doc.add_heading(s[2:].strip(), 0)
        elif s.startswith("## "):
            doc.add_heading(s[3:].strip(), 1)
        elif s.startswith("### "):
            doc.add_heading(s[4:].strip(), 2)
        elif s.lstrip().startswith(("- ", "* ", "• ")):
            p = doc.add_paragraph(style="List Bullet")
            _runs(p, s.lstrip()[2:])
        elif not s:
            doc.add_paragraph()
        else:
            _runs(doc.add_paragraph(), s)
    doc.save(path)


def _runs(p, text):
    for i, part in enumerate(text.split("**")):
        if part:
            p.add_run(part).bold = i % 2 == 1


def save_documents(job_id, cv_markdown, cover_markdown):
    j = job(job_id) or {"title": job_id or "job", "company": ""}
    folder = os.path.join(APPS_DIR, re.sub(r"[^\w-]+", "_", f"{j['company']}_{j['title']}")[:80].strip("_"))
    os.makedirs(folder, exist_ok=True)
    name = config.get("user_name", "Rehan")
    cv = os.path.join(folder, f"CV_{name}_Jamal.docx")
    cover = os.path.join(folder, f"Cover_Letter_{name}_Jamal.docx")
    if cv_markdown:
        _write_docx(cv, cv_markdown)
    if cover_markdown:
        _write_docx(cover, cover_markdown)
    rows = _q("SELECT id FROM applications WHERE job_id=?", (job_id,)) if job_id else []
    if rows:
        update_application(rows[0][0], cv_path=cv, cover_path=cover)
    elif job_id:
        aid = add_application(job_id, status="Preparing")
        update_application(aid, cv_path=cv, cover_path=cover)
    return folder, cv if cv_markdown else "", cover if cover_markdown else ""


# ------------------------------------------------------------------ daily background scan
def daily_scan():
    last = config.get("career_last_search") or 0
    if time.time() - last < 20 * 3600 or not config.get("career_daily", True):
        return
    try:
        new, total = run_search()
        good = [x for x in new if x[0] >= 70]
        if good:
            msg = f"💼 {len(good)} new good job matches today: " + "; ".join(
                f"{j['title']} ({j['location']}, {sc}%)" for sc, _, j in good[:5])
            runtime.emit("alert", msg)
            try:
                from tools import notify
                notify.send(msg)
            except Exception:
                pass
        due = follow_ups_due()
        if due:
            runtime.emit("alert", "💼 Follow up these applications (10+ days, no answer): "
                         + "; ".join(f"{a['company']} - {a['title']}" for a in due[:5]))
    except Exception as e:
        runtime.emit("error", f"daily job search: {e}")


# ------------------------------------------------------------------ AI tools
def _jline(j):
    return (f"[{j['id']}] {j['score']}% | {j['title'][:80]} | {j['company'] or '-'} | {j['location'] or j['country']} | "
            f"{j['source']} | {j['status']}\n      {j['url']}\n      why: {j['reasons']}")


@tool("SEARCH JOBS for Rehan now (Germany official job board + Arbeitnow + Malta/UK/Ireland/Netherlands/Europe job "
      "sites) and rank them by how well they match his profile.",
      {"countries": ("string", "comma list: Germany, Malta, UK, Ireland, Netherlands, Europe (default from settings)"),
       "keywords": ("string", "job titles, comma list (default: his target roles)")})
def job_search(countries="", keywords=""):
    runtime.emit("status", "Searching jobs...")
    cs = [c.strip() for c in countries.split(",") if c.strip()] or None
    ks = [k.strip() for k in keywords.split(",") if k.strip()] or None
    new, total = run_search(cs, ks)
    best = jobs(55, days=30, limit=25)
    return (f"Searched {total} postings, {len(new)} new. Best matches (last 30 days):\n"
            + "\n".join(_jline(j) for j in best))


@tool("List saved job matches (best first).",
      {"min_score": ("integer", "default 60"), "days": ("integer", "found in last N days, default 30"),
       "status": ("string", "new / saved / applied / hidden (empty = all)")})
def job_list(min_score=60, days=30, status=""):
    rows = jobs(int(min_score or 60), status, int(days or 30), limit=40)
    return "\n".join(_jline(j) for j in rows) if rows else "No matching jobs saved yet - use job_search."


@tool("Open one job: full details + his profile + his CV text, so you can write a TAILORED CV and cover letter.",
      {"job_id": ("string", "id from job_list")}, required=["job_id"])
def job_view(job_id):
    j = job(job_id)
    if not j:
        return "No such job id."
    desc = j["description"]
    if len(desc) < 400 and j["url"].startswith("http"):
        try:
            from tools.web import page_text
            desc = page_text(j["url"], 6000)
        except Exception:
            pass
    cv = cv_text()
    return (_jline(j) + "\n\nJOB TEXT:\n" + desc[:6000] + "\n\nHIS PROFILE:\n" + profile()
            + ("\n\nHIS CURRENT CV:\n" + cv if cv else "\n\n(No CV file set - SuperAI > Career > Profile.)"))


VISA_ROUTES = """Visa / work-permit routes for a non-EU IT professional with 16+ years' experience and NO bachelor's degree:
- Germany: EU Blue Card (job offer + gross salary above the current annual threshold - VERIFY the 2026 figure online).
  Germany also has an 'IT specialist' route and the Skilled Worker path (recognised professional experience) where a
  degree is NOT always required for experienced IT people. German helps but many IT roles run in English.
- Ireland: Critical Skills Employment Permit - most IT roles are on the Critical Skills list; strong experience + salary
  can qualify without a degree. English-speaking.
- Netherlands: Highly Skilled Migrant - the employer must be an IND 'recognised sponsor'; a salary threshold applies;
  it is salary/skill based, NOT degree based. English is widely used in tech.
- Malta: Key Employee Initiative / Single Permit - English-speaking, lower salary bar, common for non-EU IT staff.
- UK: Skilled Worker visa - needs a licensed sponsor + eligible occupation (IT usually eligible) + salary threshold;
  Global Talent for recognised experts. No degree required if the job and salary qualify.
Always CHECK the current salary thresholds and eligible/shortage-occupation lists online - they change every year."""


@tool("Relocation FIT for a job: the best visa/work-permit route for Rehan (16y IT experience, NO degree), whether the "
      "pay meets that route's threshold, and the net salary after tax compared to his TAX-FREE Dubai package. "
      "Use web search for the current 2026 thresholds.",
      {"job_id": ("string", "id from job_list")}, required=["job_id"])
def relocation_fit(job_id):
    base = job_view(job_id)
    if base.startswith("No such job"):
        return base
    return (base + "\n\n==== VISA ROUTES (reference) ====\n" + VISA_ROUTES +
            "\n\n==== ANSWER THESE 4 POINTS (short, honest) ====\n"
            "1) Best visa route for THIS country and me, and do I qualify WITHOUT a degree? (yes / likely / no + why)\n"
            "2) Does the job's salary meet that route's CURRENT threshold? Search the web for the 2026 figure and compare.\n"
            "3) Estimate the NET salary after income tax + social contributions, then compare it to my TAX-FREE Dubai "
            "pay, and note typical rent / cost of living in that city.\n"
            "4) Verdict: Apply / Maybe / Skip - one line with the single biggest reason.\n"
            "Never invent a degree or certificate I do not have.")


@tool("Save a TAILORED CV and COVER LETTER for a job as Word files (write them in markdown: '# Name', '## Section', "
      "'- bullet', **bold**). Only use true facts from his profile/CV - never invent experience or degrees.",
      {"job_id": ("string", "job id"), "cv": ("string", "full CV text (markdown)"),
       "cover_letter": ("string", "full cover letter (markdown)")}, required=["job_id"])
def job_documents(job_id, cv="", cover_letter=""):
    folder, cvp, cop = save_documents(job_id, cv, cover_letter)
    return f"Saved in {folder}:\n{cvp}\n{cop}\nHe can review them in Word and then apply himself."


@tool("Application TRACKER: add an application, change its status (Applied, Interview, Second interview, Offer, "
      "Rejected, No answer, Withdrawn), or list all applications with follow-ups due.",
      {"action": ("string", "list | add | update"), "job_id": ("string", "job id (for add)"),
       "application_id": ("integer", "application number (for update)"), "status": ("string", ""),
       "next_step": ("string", "e.g. 'HR call Tue 10:00'"), "notes": ("string", ""),
       "title": ("string", "job title if not from job_list"), "company": ("string", ""), "url": ("string", "")})
def job_applications(action="list", job_id="", application_id=0, status="", next_step="", notes="", title="",
                     company="", url=""):
    if action == "add":
        aid = add_application(job_id, title, company, "", url, status or "Applied", notes)
        return f"Application #{aid} saved."
    if action == "update":
        update_application(application_id, status=status, next_step=next_step, notes=notes)
        return f"Application #{application_id} updated."
    apps = applications()
    if not apps:
        return "No applications yet."
    lines = []
    for a in apps:
        when = dt.datetime.fromtimestamp(a["applied"]).strftime("%d %b") if a["applied"] else "-"
        fu = " FOLLOW UP NOW" if a in follow_ups_due() else ""
        lines.append(f"#{a['id']} {a['status']}{fu} | {a['title']} | {a['company']} | applied {when} | "
                     f"{a['next_step'] or ''} {a['notes'] or ''}")
    by = {}
    for a in apps:
        by[a["status"]] = by.get(a["status"], 0) + 1
    return "Summary: " + ", ".join(f"{k} {v}" for k, v in by.items()) + "\n" + "\n".join(lines)


@tool("Start an INTERVIEW PRACTICE: returns his profile and the job (if given) so you can ask realistic interview "
      "questions one by one, wait for his answer, then score it and show a better answer.",
      {"job_id": ("string", "optional job id"), "kind": ("string", "technical | hr | manager | mixed")})
def interview_practice(job_id="", kind="mixed"):
    j = job(job_id) if job_id else None
    return ("INTERVIEW PRACTICE MODE - ask ONE question at a time, wait for his answer, then: score 1-10, what was "
            "good, what was missing, and a model answer using the STAR method (Situation, Task, Action, Result) "
            "with his real experience. 8-10 questions, " + kind + " style. Mix: his 450-user IT department, "
            "Microsoft 365 / Intune / AD, incidents, budget/vendors, leading technicians, why Europe, salary.\n\n"
            f"PROFILE:\n{profile()}" + (f"\n\nJOB:\n{j['title']} at {j['company']} ({j['location']})\n"
                                        f"{j['description'][:3000]}" if j else ""))


# ------------------------------------------------------------------ background: prepare application queue (safe)
def _cover_letter(j, cv):
    """Draft a tailored cover letter for one job via the local brain. Returns markdown or ''."""
    from core.llm import main_brain, strip_think
    sys = (
        "You are writing a short, professional cover letter for Rehan Jamal applying to one specific IT job. "
        "Use ONLY true facts from his profile and CV. NEVER invent degrees, certifications, or EU/EEA work "
        "authorization. He holds a Pakistani passport and NEEDS visa sponsorship, so if the job allows sponsorship "
        "or relocation, state honestly that he is open to relocation and requires visa sponsorship. "
        "4 short paragraphs maximum, specific to this job, ready to send. Output markdown: a greeting, the body, and "
        "a sign-off with his name. Leave no blank placeholders."
    )
    user = (
        f"JOB\nTitle: {j.get('title')}\nCompany: {j.get('company') or 'the company'}\n"
        f"Location: {j.get('location') or j.get('country')}\n"
        f"Description: {(j.get('description') or '')[:1500]}\n\n"
        f"HIS PROFILE\n{profile()}\n\nHIS CV (extract)\n{cv[:3000]}\n\n"
        "Write the tailored cover letter now."
    )
    try:
        r = main_brain().chat([{"role": "system", "content": sys}, {"role": "user", "content": user}])
        return strip_think(r.get("content", "") or "").strip()
    except Exception as e:
        runtime.emit("error", f"cover letter: {e}")
        return ""


def _already_queued(job_id):
    return bool(_q("SELECT 1 FROM applications WHERE job_id=? LIMIT 1", (job_id,)))


def _mentions_sponsor(j):
    t = ((j.get("title") or "") + " " + (j.get("description") or "")).lower()
    return any(w in t for w in ("sponsor", "relocation", "relocate", "work permit", "visa"))


_JUNK = ("how to become", "jobs in malta", "index page", "download", "forum", "search tech",
         "optimizerduck", "what is", "salary guide", "- october", "- november", "- december",
         "top 10", "best jobs", "job openings |", "careers |", "browse ", "listings")


def _looks_like_junk(j):
    title = (j.get("title") or "").lower()
    url = (j.get("url") or "").lower()
    if any(w in title for w in _JUNK):
        return True
    if any(x in url for x in ("/search", "/browse", "/jobs/it-", "/category", "forum", "/index")):
        return True
    # must look like a single posting: has a company OR an obvious role word
    role_ok = any(w in title for w in ("administrator", "manager", "engineer", "support",
                                       "specialist", "technician", "sysadmin", "it lead", "head of it"))
    return not (j.get("company") or role_ok)


def prepare_batch(countries=None, limit=5, min_score=50, sponsor_first=True):
    """
    Background-SAFE pipeline: search the given countries (default Malta + Poland), pick the best
    sponsored / easy-to-get matches, draft a TAILORED cover letter for each, save the Word files, and
    queue them as 'Preparing' applications for Rehan to REVIEW and send himself. It never submits,
    logs in, or applies to anything - the final click stays with him. Returns a short text summary.
    """
    countries = countries or ["Malta", "Poland"]
    try:
        run_search(countries, None)
    except Exception as e:
        runtime.emit("error", f"job search: {e}")
    pool = jobs(int(min_score), days=30, limit=80)
    pool = [j for j in pool if (j.get("country") in countries) or
            any((c.lower() in ((j.get("location") or "")).lower()) for c in countries)]
    if sponsor_first:
        pool.sort(key=lambda j: (0 if _mentions_sponsor(j) else 1, -int(j.get("score") or 0)))
    cv = cv_text()
    made = []
    for j in pool:
        if len(made) >= int(limit):
            break
        if _already_queued(j["id"]):
            continue
        if _looks_like_junk(j):      # skip aggregator / forum / "how to" / download pages
            continue
        cover = _cover_letter(j, cv)
        if not cover:
            continue
        save_documents(j["id"], "", cover)        # only the cover letter is drafted; CV stays his existing file
        # point the queued application at his REAL CV file (so review has both CV + cover)
        try:
            real_cv = config.get("cv_path", "")
            if not (real_cv and os.path.exists(real_cv)):
                import glob
                g = sorted(glob.glob(os.path.join(DATA_DIR, "career", "*.docx")), key=os.path.getmtime)
                real_cv = g[-1] if g else ""
            rows = _q("SELECT id FROM applications WHERE job_id=?", (j["id"],))
            if rows and real_cv:
                update_application(rows[0][0], cv_path=real_cv)
        except Exception:
            pass
        set_status(j["id"], "saved")
        made.append(j)
    if made:
        msg = (f"Job Finder prepared {len(made)} application(s) to REVIEW ({', '.join(countries)}):\n"
               + "\n".join(f"- {j['score']}% {j['title'][:60]} | {j['company'] or '-'} "
                           f"({j['location'] or j['country']}){'  [sponsorship/relocation]' if _mentions_sponsor(j) else ''}"
                           for j in made)
               + "\nOpen SuperAI -> Career -> Applications to review the cover letter and apply yourself.")
        runtime.emit("alert", "💼 " + msg)
        try:
            from tools import notify
            notify.send("💼 " + msg)
        except Exception:
            pass
        return msg
    return f"Job Finder: searched {', '.join(countries)} - no new sponsored matches to prepare right now."


@tool("JOB FINDER (safe, made for the background agent): search Malta & Poland, rank sponsored / easy-to-get IT roles, "
      "draft a TAILORED cover letter for each top match, save the Word files, and queue them as 'Preparing' "
      "applications for Rehan to review and send himself. Never applies, logs in, or submits anything.",
      {"countries": ("string", "comma list, default 'Malta,Poland'"),
       "limit": ("integer", "how many to prepare, default 5"),
       "min_score": ("integer", "minimum match score, default 60")})
def prepare_applications(countries="", limit=5, min_score=60):
    cs = [c.strip() for c in countries.split(",") if c.strip()] or ["Malta", "Poland"]
    return prepare_batch(cs, int(limit or 5), int(min_score or 60))
