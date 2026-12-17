"""
WEB APP STUDIO - the "software inside" a website made by Website Studio (make_website / choose_design).

A website can get real working parts, chosen for what the business needs:
    contact      messages stored in the admin panel (+ e-mail to you)
    booking      online appointments: services, opening days/hours, free time slots, no double booking
    shop         products + cart + checkout -> orders (cash on delivery / bank transfer note), stock
    quote        quotation / RFQ requests with attachment
    jobs         job openings + applications with CV upload
    tickets      customer support requests
    blog         news / blog posts written in the admin panel
    portfolio    projects written in the admin panel (pictures, client, location, year)
    newsletter   e-mail sign-ups
    track        customers check the status of a booking / order / request with their reference (BK-7KQ2MX)
+ an ADMIN PANEL (website/admin/): log in, see and answer everything, change status, write a note the customer sees,
  add products / posts / jobs / projects with pictures, booking hours + holidays, export to Excel (CSV), staff users.

How it is built: api.php (PHP + SQLite - runs on normal cPanel / shared hosting, no database setup) + web-app.js/css
(widgets in the website's own design) + admin/index.html. Test on this PC with test_website (SuperAI downloads a portable
PHP the first time), then upload the hosting zip (website_hosting_package).
Honest limits: no card payments (needs a payment provider account - Stripe / Telr / PayTabs - can be added later),
e-mails are sent by the hosting's PHP mail.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import zipfile

try:
    from tools.registry import tool
except Exception:
    def tool(*a, **k):
        return lambda f: f

from tools import web_studio as W

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_apps_kit")
OUT = W.OUT
E = W.E

F = lambda k, label, type="text", req=False, **kw: dict(k=k, label=label, type=type, req=req, **kw)
NAME, EMAIL, PHONE = F("name", "Your name", req=True), F("email", "Email", "email", True), F("phone", "Phone / WhatsApp", "tel")

# ------------------------------------------------------------------ the modules
MODULES = {
    "contact": dict(title="Contact us", detect=r".", page=None,
                    colls={"contact": dict(label="Messages", one="message", kind="submission", public_create=True, ref="MS",
                                           statuses=["New", "Replied", "Closed"],
                                           fields=[NAME, EMAIL, PHONE, F("message", "Message", "textarea", True)])}),
    "booking": dict(title="Book an appointment", nav="Book online", slug="booking",
                    detect=r"book|appointment|reserv|schedul|slot|consult|salon|clinic|dental|doctor|spa|barber|gym|class|session|tutor",
                    subtitle="Choose a service, a day and a free time - you get a reference number at once.",
                    colls={"booking": dict(label="Bookings", one="booking", kind="booking", ref="BK",
                                           statuses=["Pending", "Confirmed", "Done", "No-show", "Cancelled"],
                                           fields=[NAME, F("phone", "Phone / WhatsApp", "tel", True), F("email", "Email", "email"),
                                                   F("notes", "Notes", "textarea")])}),
    "shop": dict(title="Shop", nav="Shop", slug="shop",
                 detect=r"shop|store|sell|product|e-?commerce|order online|delivery|boutique|retail|bakery|cake|menu|catalog",
                 subtitle="Order online - pay on delivery or by bank transfer.",
                 colls={"product": dict(label="Products", one="product", kind="content", public_list=True,
                                        fields=[F("name", "Product name", req=True), F("price", "Price", "number", True),
                                                F("category", "Category"), F("image", "Picture", "image"),
                                                F("description", "Description", "textarea"), F("stock", "Stock (empty = unlimited)", "number"),
                                                F("published", "Show on website", "bool")]),
                        "order": dict(label="Orders", one="order", kind="order", ref="OR",
                                      statuses=["New", "Confirmed", "Out for delivery", "Delivered", "Cancelled"],
                                      fields=[NAME, F("phone", "Phone / WhatsApp", "tel", True), F("email", "Email", "email"),
                                              F("address", "Delivery address", "textarea", True), F("notes", "Notes", "textarea")])}),
    "quote": dict(title="Request a quotation", nav="Get a quote", slug="quote",
                  detect=r"quot|estimate|rfq|tender|proposal|contract|construction|fit-?out|mep|engineering|interior|renovat|supply|b2b",
                  subtitle="Tell us about your project - we reply with a quotation.",
                  colls={"quote": dict(label="Quotation requests", one="quotation request", kind="submission", public_create=True, ref="QT",
                                       statuses=["New", "In review", "Quoted", "Won", "Lost"],
                                       fields=[NAME, F("company", "Company"), EMAIL, PHONE, F("service", "Service", "select", options=[]),
                                               F("location", "Project location"), F("budget", "Budget (optional)"),
                                               F("details", "Project details", "textarea", True), F("file", "Drawing / document (optional)", "file")])}),
    "jobs": dict(title="Careers", nav="Careers", slug="careers", detect=r"career|job|hiring|vacanc|recruit|join our team",
                 subtitle="Open positions - apply online with your CV.",
                 colls={"job": dict(label="Job openings", one="job", kind="content", public_list=True,
                                    fields=[F("title", "Job title", req=True), F("location", "Location"),
                                            F("type", "Type", "select", options=["Full time", "Part time", "Contract", "Internship"]),
                                            F("description", "Description", "textarea"), F("published", "Show on website", "bool")]),
                        "application": dict(label="Job applications", one="job application", kind="submission", public_create=True, ref="JB",
                                            statuses=["New", "Shortlisted", "Interview", "Rejected", "Hired"],
                                            fields=[F("job", "Job"), NAME, EMAIL, F("phone", "Phone", "tel", True),
                                                    F("cv", "CV (PDF or Word)", "file", True), F("cover", "Short message", "textarea")])}),
    "tickets": dict(title="Customer support", nav="Support", slug="support",
                    detect=r"support|help ?desk|ticket|complain|service request|maintenance|repair|warranty|it service",
                    subtitle="Tell us the problem - you get a ticket number to follow it.",
                    colls={"ticket": dict(label="Support tickets", one="support ticket", kind="submission", public_create=True, ref="TK",
                                          statuses=["Open", "In progress", "Waiting for customer", "Resolved", "Closed"],
                                          fields=[NAME, EMAIL, PHONE, F("subject", "Subject", req=True),
                                                  F("priority", "Priority", "select", options=["Normal", "Urgent"]),
                                                  F("details", "Details", "textarea", True), F("file", "Screenshot / photo (optional)", "file")])}),
    "blog": dict(title="News & articles", nav="News", slug="news", detect=r"blog|news|article|update|insight|press",
                 colls={"post": dict(label="Blog / News", one="post", kind="content", public_list=True,
                                     fields=[F("title", "Title", req=True), F("date", "Date", "date"), F("image", "Picture", "image"),
                                             F("summary", "Short summary", "textarea"), F("body", "Text", "textarea", max=40000),
                                             F("published", "Show on website", "bool")])}),
    "portfolio": dict(title="Our projects", nav="Portfolio", slug="portfolio", detect=r"portfolio|our projects|gallery of work|case stud",
                      colls={"project": dict(label="Projects", one="project", kind="content", public_list=True,
                                             fields=[F("title", "Project", req=True), F("client", "Client"), F("location", "Location"),
                                                     F("year", "Year"), F("status", "Status", "select", options=["Completed", "Ongoing"]),
                                                     F("image", "Picture", "image"), F("description", "Description", "textarea"),
                                                     F("published", "Show on website", "bool")])}),
    "newsletter": dict(title="Stay updated", detect=r"newsletter|subscribe|mailing list|offers by email", page=None,
                       subtitle="Get our news and offers by e-mail.",
                       colls={"subscriber": dict(label="Newsletter", one="subscriber", kind="submission", public_create=True,
                                                 statuses=["Active", "Unsubscribed"], fields=[EMAIL])}),
    "track": dict(title="Track your request", nav="Track", slug="track", detect=r"track|status", auto=False,
                  subtitle="Enter the reference you received (for example BK-7KQ2MX).", colls={}),
}
WIDGET = {"booking": ("booking", ""), "shop": ("shop", ""), "quote": ("form", "quote"), "jobs": ("jobs", ""),
          "tickets": ("form", "ticket"), "blog": ("list", "post"), "portfolio": ("list", "project"),
          "newsletter": ("newsletter", ""), "track": ("track", "")}
ALIASES = {"appointment": "booking", "appointments": "booking", "bookings": "booking", "store": "shop", "ecommerce": "shop",
           "orders": "shop", "products": "shop", "quotation": "quote", "quotes": "quote", "rfq": "quote", "careers": "jobs",
           "job": "jobs", "hr": "jobs", "support": "tickets", "ticket": "tickets", "helpdesk": "tickets", "news": "blog",
           "posts": "blog", "projects": "portfolio", "subscribe": "newsletter", "tracking": "track", "messages": "contact"}


def detect_modules(text):
    """Which software parts does this business need?  (contact always; track when anything gives a reference)"""
    t = (text or "").lower()
    mods = ["contact"] + [k for k, m in MODULES.items() if k not in ("contact", "track") and m.get("auto", True)
                          and re.search(m["detect"], t)]
    if any(m in mods for m in ("booking", "shop", "quote", "tickets", "jobs")):
        mods.append("track")
    return mods


def parse_modules(features, text):
    f = (features or "auto").strip().lower()
    if f in ("", "auto"):
        return detect_modules(text)
    out = ["contact"]
    for w in re.split(r"[,\s;/+]+", f):
        w = ALIASES.get(w, w)
        if w in MODULES and w not in out:
            out.append(w)
    if any(m in out for m in ("booking", "shop", "quote", "tickets", "jobs")) and "track" not in out:
        out.append("track")
    return out


# ------------------------------------------------------------------ spec changes
def _spec_text(spec):
    return json.dumps(spec, ensure_ascii=False)


def _services(spec):
    names = []
    for p in spec.get("pages") or []:
        for s in p.get("sections") or []:
            if s.get("type") in ("features", "pricing"):
                for i in (s.get("items") or s.get("plans") or [])[:8]:
                    n = (i.get("title") or i.get("name") or "").strip()
                    if n and n not in names and len(n) < 60:
                        names.append(n)
    return names[:8]


def attach(spec, modules, notify_email="", currency="AED", admin_email=""):
    """Add the software parts to a website spec (pages / sections + app settings). Returns the spec."""
    spec = dict(spec)
    pages = spec.get("pages") or [{"slug": "index", "title": "Home", "sections": spec.get("sections", [])}]
    spec["pages"] = pages
    multi = len(pages) > 1
    old = spec.get("apps") or {}
    services = _services(spec)
    apps = dict(old)
    apps.update(modules=modules, currency=(currency or old.get("currency") or "AED").upper()[:3],
                notify_email=notify_email or old.get("notify_email") or _find_email(spec),
                admin_email=admin_email or old.get("admin_email") or notify_email or _find_email(spec) or "admin@example.com")
    if "booking" in modules and not apps.get("booking"):
        apps["booking"] = {"services": [{"name": n, "minutes": 30} for n in services[:6]] or [{"name": "Appointment", "minutes": 30}],
                           "days": [0, 1, 2, 3, 4, 6], "open": "09:00", "close": "18:00", "slot": 30, "capacity": 1,
                           "closed_dates": [], "days_ahead": 30, "tz": "Asia/Dubai", "min_notice_hours": 2}
    apps.setdefault("payment_note", "Payment: cash on delivery or bank transfer - we confirm your order by phone / WhatsApp.")
    apps["services"] = services
    spec["apps"] = apps
    spec["form_endpoint"] = "api.php?a=create&c=contact"          # the normal contact form -> admin panel too

    # remove app sections / pages we made before (they are rebuilt from the module list)
    for p in pages:
        p["sections"] = [s for s in p.get("sections", []) if s.get("type") != "app"]
    pages[:] = [p for p in pages if not p.get("_app")]
    if isinstance(spec.get("menu"), list):
        spec["menu"] = [m for m in spec["menu"] if not m.get("_app")]

    def sec(mod, alt=False):
        m = MODULES[mod]
        w, c = WIDGET[mod]
        return {"type": "app", "app": w, "c": c, "id": m.get("slug") or mod, "title": m["title"], "subtitle": m.get("subtitle", ""),
                "eyebrow": "", "alt": alt, "nav": m.get("nav") or m["title"][:22]}

    home = pages[0]["sections"]
    contact_at = next((i for i, s in enumerate(home) if s.get("type") in ("contact", "offices")), len(home))
    for mod in modules:
        if mod == "contact" or mod not in WIDGET:
            continue
        m = MODULES[mod]
        if mod == "newsletter":
            home.insert(contact_at, sec(mod, alt=True))
            contact_at += 1
            continue
        if multi:
            existing = next((p for p in pages if p.get("slug") == m["slug"]), None)
            if existing:                                          # e.g. corporate "careers" page -> add the real application part
                existing["sections"] = [s for s in existing["sections"] if s.get("type") != "careers"] + [sec(mod)]
                continue
            page = {"slug": m["slug"], "title": m.get("nav") or m["title"], "_app": True,
                    "sections": [{"type": "pagehead", "crumb": m.get("nav") or m["title"], "title": m["title"], "subtitle": m.get("subtitle", "")},
                                 dict(sec(mod), title="", subtitle="")]}
            if mod == "track":
                page["hidden"] = False
            pages.append(page)
            if isinstance(spec.get("menu"), list):
                spec["menu"].append({"title": m.get("nav") or m["title"], "slug": m["slug"], "_app": True})
        else:
            home.insert(contact_at, sec(mod, alt=bool(len(home) % 2)))
            contact_at += 1
    if "booking" in modules:
        spec["nav_cta"] = {"text": "Book now", "link": "booking.html" if multi else "#booking"}
    elif "shop" in modules and multi:
        spec["nav_cta"] = {"text": "Shop now", "link": "shop.html"}
    elif "quote" in modules:
        spec["nav_cta"] = {"text": "Get a quote", "link": "quote.html" if multi else "#quote"}
    return spec


def _find_email(spec):
    m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", _spec_text(spec))
    return m.group(0) if m else ""


def app_json(spec):
    """app.json for api.php (public - no secrets)."""
    apps = spec.get("apps") or {}
    mods = apps.get("modules") or ["contact"]
    colls = {}
    for mod in mods:
        for k, c in MODULES.get(mod, {}).get("colls", {}).items():
            c = json.loads(json.dumps(c))
            for f in c.get("fields", []):
                if f["k"] == "service" and f["type"] == "select":
                    f["options"] = apps.get("services") or []
                    if not f["options"]:
                        f["type"] = "text"
            colls[k] = c
    return {"version": 1, "brand": spec.get("brand", "Website"), "currency": apps.get("currency", "AED"),
            "lang": spec.get("lang", "en"), "modules": mods, "collections": colls,
            "booking": apps.get("booking") or {}, "notify_email": apps.get("notify_email", ""),
            "payment_note": apps.get("payment_note", ""), "delivery_fee": apps.get("delivery_fee", 0)}


def login_file(folder):
    return folder.rstrip("\\/") + ".ADMIN-LOGIN.txt"


def write_backend(spec, folder):
    """Copy the software into the website folder (called by build_site when the spec has 'apps')."""
    apps = spec.get("apps") or {}
    os.makedirs(os.path.join(folder, "assets"), exist_ok=True)
    os.makedirs(os.path.join(folder, "admin"), exist_ok=True)
    shutil.copy2(os.path.join(KIT, "api.php"), os.path.join(folder, "api.php"))
    shutil.copy2(os.path.join(KIT, "web-app.js"), os.path.join(folder, "assets", "web-app.js"))
    shutil.copy2(os.path.join(KIT, "web-app.css"), os.path.join(folder, "assets", "web-app.css"))
    shutil.copy2(os.path.join(KIT, "admin.html"), os.path.join(folder, "admin", "index.html"))
    with open(os.path.join(folder, "app.json"), "w", encoding="utf-8") as f:
        json.dump(app_json(spec), f, ensure_ascii=False, indent=1)
    with open(os.path.join(folder, ".htaccess"), "w", encoding="utf-8") as f:
        f.write("Options -Indexes\n<Files \"config.php\">\nRequire all denied\n</Files>\n<FilesMatch \"\\.(sqlite|log)$\">\nRequire all denied\n</FilesMatch>\n")
    cfg = os.path.join(folder, "config.php")
    if not os.path.exists(cfg):                                   # first time: secret folder name + first admin login
        pw = secrets.token_urlsafe(9)
        salt = secrets.token_hex(8)
        email = (apps.get("admin_email") or "admin@example.com").lower()
        data_dir = "data_" + secrets.token_hex(10)
        with open(cfg, "w", encoding="utf-8") as f:
            f.write("<?php\n// Made by SuperAI - keep private. First login: see the .ADMIN-LOGIN.txt file next to the website folder.\n"
                    f"return ['secret' => '{secrets.token_hex(24)}', 'data_dir' => '{data_dir}',\n"
                    f"        'admin_email' => '{email}', 'admin_salt' => '{salt}',\n"
                    f"        'admin_sha256' => '{hashlib.sha256((salt + pw).encode()).hexdigest()}'];\n")
        with open(login_file(folder), "w", encoding="utf-8") as f:
            f.write(f"ADMIN PANEL of {spec.get('brand', '')}\n\nAddress:  <your website>/admin/\nEmail:    {email}\nPassword: {pw}\n\n"
                    "Change the password after the first login (Users & password).\nThis file is NOT uploaded to the hosting.\n")
    return True


def sec_app(s, ctx):
    """<section> with a working widget (called by web_studio for sections of type 'app')."""
    attrs = f'data-app="{E(s.get("app", "form"))}"' + (f' data-c="{E(s.get("c"))}"' if s.get("c") else "")
    alt = ' class="alt"' if s.get("alt") else ""
    return f'<section{alt} id="{E(s.get("id") or s.get("app"))}"><div class="wrap">{W._head(s)}<div {attrs}></div></div></section>'


def preserve(old, new):
    """edit_website: the AI rewrote the content - keep the software parts."""
    if old.get("apps") and not new.get("apps"):
        return attach(new, old["apps"].get("modules") or ["contact"], old["apps"].get("notify_email", ""),
                      old["apps"].get("currency", "AED"), old["apps"].get("admin_email", ""))
    if new.get("apps"):
        return attach(new, new["apps"].get("modules") or ["contact"])
    return new


# ------------------------------------------------------------------ local test server (portable PHP)
PHP_URL = "https://windows.php.net/downloads/releases/latest/php-8.3-nts-Win32-vs16-x64-latest.zip"
_SRV = {"proc": None, "port": 0, "folder": ""}


def _php_dir():
    try:
        from core.config import ROOT
    except Exception:
        ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(ROOT, "ext", "php")


def find_php(download=True):
    exe = shutil.which("php")
    if exe:
        return exe
    d = _php_dir()
    exe = os.path.join(d, "php.exe")
    if os.path.exists(exe):
        return exe
    if not download:
        return None
    import requests
    W._say("🌐 Web App: downloading portable PHP for testing (one time, ~30 MB)...")
    os.makedirs(d, exist_ok=True)
    z = os.path.join(d, "php.zip")
    with requests.get(PHP_URL, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(z, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    with zipfile.ZipFile(z) as zf:
        zf.extractall(d)
    os.remove(z)
    with open(os.path.join(d, "php.ini"), "w") as f:
        f.write("extension_dir=\"ext\"\nextension=pdo_sqlite\nextension=sqlite3\nextension=mbstring\nextension=fileinfo\n"
                "extension=openssl\nupload_max_filesize=10M\npost_max_size=12M\ndate.timezone=Asia/Dubai\n")
    return exe


def _port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _resolve(name):
    folder = os.path.join(OUT, (name or "").strip())
    if not name or not os.path.exists(os.path.join(folder, "spec.json")):
        have = sorted(d for d in os.listdir(OUT) if os.path.isdir(os.path.join(OUT, d))) if os.path.isdir(OUT) else []
        return None, f"No website named '{name}'. Existing: {', '.join(have) or 'none'}."
    return folder, ""


# ------------------------------------------------------------------ tools
@tool("ADD SOFTWARE INSIDE A WEBSITE made by make_website: real working parts the business needs - online booking (appointments, "
      "free time slots), online shop (products, cart, orders, stock), quotation requests, job openings + CV applications, customer "
      "support tickets, blog/news, project portfolio, newsletter, order/booking tracking - plus an ADMIN PANEL (website/admin) to "
      "manage everything. PHP + SQLite: works on normal cPanel hosting. Then use test_website to try it.",
      {"name": ("string", "website folder name (from make_website)"),
       "features": ("string", "auto (choose from the business) or a list: booking, shop, quote, jobs, tickets, blog, portfolio, newsletter, track"),
       "notify_email": ("string", "e-mail that receives new orders / bookings / requests (optional)"),
       "currency": ("string", "AED, USD, EUR, PKR ... (default AED)")})
def add_website_software(name, features="auto", notify_email="", currency="AED"):
    folder, err = _resolve(name)
    if err:
        return err
    try:
        spec = json.load(open(os.path.join(folder, "spec.json"), encoding="utf-8"))
        mods = parse_modules(features, _spec_text(spec))
        spec = attach(spec, mods, notify_email, currency)
        ctx = {}
        if os.path.exists(os.path.join(folder, "assets", "hero.jpg")):
            ctx = {"hero_img": "assets/hero.jpg", "about_img": "assets/about.jpg"}
        written, problems = W.build_site(spec, folder, ctx)
        W._zip(folder)
    except Exception as e:
        return f"I could NOT add the software. Tell Rehan this exact error: {type(e).__name__}: {str(e)[:300]}"
    login = open(login_file(folder), encoding="utf-8").read() if os.path.exists(login_file(folder)) else ""
    pw = re.search(r"Password: (\S+)", login)
    em = re.search(r"Email:\s+(\S+)", login)
    nice = {"contact": "contact messages", "booking": "online booking", "shop": "online shop + orders", "quote": "quotation requests",
            "jobs": "careers + CV applications", "tickets": "support tickets", "blog": "blog / news", "portfolio": "project portfolio",
            "newsletter": "newsletter", "track": "status tracking"}
    return (f"Software added to {os.path.basename(folder)}: {', '.join(nice.get(m, m) for m in mods)}. Pages: {', '.join(written)}. "
            f"Admin panel: <site>/admin/  login {em.group(1) if em else ''} / {pw.group(1) if pw else '(see .ADMIN-LOGIN.txt)'} "
            f"(saved in {login_file(folder)}). " + ("Self-check OK. " if not problems else "Self-check: " + "; ".join(problems[:4]) + ". ") +
            f"Next: test_website name='{os.path.basename(folder)}' to try booking/orders/admin on this PC, then website_hosting_package to upload.")


@tool("TEST a website with software (booking, shop, admin panel...) on this PC: starts a small local PHP web server and opens the site "
      "and its admin panel in the browser.", {"name": ("string", "website folder name")})
def test_website(name):
    folder, err = _resolve(name)
    if err:
        return err
    if not os.path.exists(os.path.join(folder, "api.php")):
        return f"'{name}' has no software yet - use add_website_software first (or just open index.html for a static site)."
    try:
        php = find_php()
    except Exception as e:
        return (f"Could not get PHP for testing ({e}). Download 'PHP 8.3 NTS x64' zip from windows.php.net and unzip it into "
                f"{_php_dir()} (php.exe must be there), then try again.")
    stop_website_test()
    port = _port()
    ini = os.path.join(os.path.dirname(php), "php.ini")
    cmd = [php] + (["-c", ini] if os.path.exists(ini) else []) + ["-S", f"127.0.0.1:{port}", "-t", folder]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    log = open(os.path.join(folder + ".test-server.log"), "w")
    p = subprocess.Popen(cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    _SRV.update(proc=p, port=port, folder=folder)
    time.sleep(1.5)
    if p.poll() is not None:
        log.close()
        tail = open(folder + ".test-server.log", encoding="utf-8", errors="replace").read()[-400:]
        return ("The PHP test server did not start. " + tail +
                " (If it says VCRUNTIME140 is missing: install 'Microsoft Visual C++ Redistributable 2015-2022 x64'.)")
    import webbrowser
    webbrowser.open(f"http://127.0.0.1:{port}/index.html")
    webbrowser.open(f"http://127.0.0.1:{port}/admin/")
    login = open(login_file(folder), encoding="utf-8").read() if os.path.exists(login_file(folder)) else ""
    pw = re.search(r"Password: (\S+)", login)
    em = re.search(r"Email:\s+(\S+)", login)
    return (f"Test server running: http://127.0.0.1:{port}/ (website) and http://127.0.0.1:{port}/admin/ (admin login "
            f"{em.group(1) if em else ''} / {pw.group(1) if pw else 'see .ADMIN-LOGIN.txt'}). Try a booking / order / form, then see it in "
            "the admin panel. E-mails are not sent on this PC (they are written to the data folder's mail.log). "
            "Test data stays on this PC - it is not put in the hosting zip. stop_website_test when finished.")


@tool("STOP the local test server started by test_website.", {})
def stop_website_test():
    p = _SRV.get("proc")
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(5)
        except Exception:
            p.kill()
        _SRV.update(proc=None)
        return "Test server stopped."
    return "No test server was running."


@tool("Make the HOSTING ZIP of a website (with its software) to upload to cPanel / any PHP hosting, with step-by-step upload "
      "instructions. Test data from this PC is NOT included.", {"name": ("string", "website folder name")})
def website_hosting_package(name):
    folder, err = _resolve(name)
    if err:
        return err
    z = folder + "-HOSTING.zip"
    skip_dirs = re.compile(r"^data_[0-9a-f]+$|^uploads$")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not skip_dirs.match(d) and d != ".history"]
            for f in files:
                if f in ("spec.json", "project.json") or f.endswith((".log", ".sqlite")):
                    continue
                p = os.path.join(root, f)
                zf.write(p, os.path.relpath(p, folder))
        has_app = os.path.exists(os.path.join(folder, "api.php"))
        zf.writestr("UPLOAD-INSTRUCTIONS.txt",
                    "1) cPanel > File Manager > public_html (or the domain's folder) > Upload this zip > Extract.\n"
                    "2) Open https://YOUR-DOMAIN/ - the website.\n" +
                    ("3) Open https://YOUR-DOMAIN/admin/ - log in with the e-mail + password from the .ADMIN-LOGIN.txt file on your PC,\n"
                     "   then change the password (Users & password) and set the notification e-mail (Settings).\n"
                     "4) Needs PHP 7.4 or newer with PDO SQLite (standard on cPanel). In cPanel > Select PHP Version, PHP 8.x.\n"
                     "5) Make one test booking / order / message and check the admin panel and your e-mail (also spam).\n"
                     "6) Turn on SSL (cPanel > SSL/TLS Status > AutoSSL) so the site opens with https://\n" if has_app else
                     "3) Static site: no PHP needed.\n") +
                    "Replace YOUR-DOMAIN in sitemap.xml with the real domain.\n")
    return (f"Hosting zip ready: {z}. Upload it in cPanel > File Manager > public_html and Extract (instructions inside). "
            + ("Admin login is in " + login_file(folder) + " (not in the zip)." if os.path.exists(login_file(folder)) else ""))
