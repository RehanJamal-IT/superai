"""
TICKET INBOX - employees report IT problems, SuperAI turns them into tickets with AI advice.

How tickets arrive (all free, no server):
  * the "METAC IT Help" phone app -> e-mail with subject "[IT-TICKET] ..." + photos, sent from the user's phone
  * any e-mail with "[IT-TICKET]" in the subject (iPhone users / PC users can do this too)
  * replies with "[Ticket #123]" in the subject -> added to ticket #123 as a note (+ new photos)

Every 2 minutes (only when Rehan switched it on in IT desk > Helpdesk) SuperAI looks in the Outlook inbox ONLY for
those subjects - it does not read other mail. For each new ticket:
  1. ticket created (category / priority / SLA automatic), photos saved in data/tickets/<number>/
  2. short "Ticket #123 received" reply to the user (fixed text, only to the company domain, max 1 per ticket,
     loop protection) - Rehan chose this; every other e-mail still asks permission
  3. SuperAI looks at the photo (vision model), reads the error text, checks similar solved tickets + memory and
     writes ADVICE: likely cause, quick fix for the user, steps for the technician
  4. alert in SuperAI + Telegram for Critical / High
"""
import base64
import json
import os
import queue
import re
import threading
import time

from core.config import config, DATA_DIR
from core.runtime import runtime
from tools.registry import tool
from tools import helpdesk as H

FILES = os.path.join(DATA_DIR, "tickets")
TAG = "[IT-TICKET]"
REPLY_RE = re.compile(r"\[(?:ticket|tkt)\s*#\s*(\d+)\]", re.I)
IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".heic")
AUTO_SUBJECT = ("automatic reply", "auto reply", "autoreply", "out of office", "undeliverable", "delivery status",
                "delivery has failed", "mail delivery", "returned mail", "abwesenheit")
URG = {"critical": "Critical", "very urgent": "Critical", "high": "High", "urgent": "High", "normal": "Normal",
       "low": "Low", "not urgent": "Low"}

watcher = None
_advice_q = queue.Queue()
_ack_log = {}           # address -> [times]
_lock = threading.Lock()


# ------------------------------------------------------------------ parse the app's e-mail
def parse_body(body):
    """The app sends 'Name: ...' lines + 'Problem:' block. Normal e-mails just become details."""
    info = {}
    lines = (body or "").replace("\r", "").split("\n")
    problem, in_problem = [], False
    for ln in lines:
        s = ln.strip()
        if s.startswith("--- sent from") or s.startswith("-- sent from"):
            break
        if s.startswith("---") and s.endswith("---"):
            continue
        m = re.match(r"^(Name|Department|Phone|Mobile|Location|Office|Category|Urgency|Priority|Device|Computer|GPS|Map|Sent to|"
                     r"Email)\s*:\s*(.*)$", s, re.I)
        if m and not in_problem:
            info[m.group(1).lower()] = m.group(2).strip()
            continue
        if re.match(r"^(Problem|Issue|Description)\s*:", s, re.I):
            in_problem = True
            rest = s.split(":", 1)[1].strip()
            if rest:
                problem.append(rest)
            continue
        if in_problem or not info:
            problem.append(ln.rstrip())
    text = "\n".join(problem).strip() or (body or "").strip()
    # never keep passwords in tickets
    text = re.sub(r"(?i)((?:password|passwort|pwd|pin)\s*[:=]\s*)\S+", r"\1[hidden]", text)
    return info, text[:6000]


def _clean_subject(subject):
    s = re.sub(re.escape(TAG), "", subject or "", flags=re.I).strip(" -:")
    return s or "IT problem"


# ------------------------------------------------------------------ Outlook (background thread)
def _outlook_ns():
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        ol = win32com.client.GetActiveObject("Outlook.Application")
    except Exception:
        ol = win32com.client.Dispatch("Outlook.Application")
    return ol, ol.GetNamespace("MAPI")


def _sender(it):
    addr = ""
    try:
        addr = it.SenderEmailAddress or ""
        if addr.upper().startswith("/O="):
            addr = it.Sender.GetExchangeUser().PrimarySmtpAddress
    except Exception:
        pass
    return (it.SenderName or "").strip(), (addr or "").strip()


def _plain_ts(t):
    """Outlook time -> local timestamp (same way as the rest of SuperAI)."""
    import datetime as dt
    return dt.datetime(t.year, t.month, t.day, t.hour, t.minute, t.second).timestamp()


def _own_address(ns):
    try:
        own = ns.CurrentUser.AddressEntry.GetExchangeUser().PrimarySmtpAddress
        if own:
            config.set("helpdesk_own_email", own)
            return own.lower()
    except Exception:
        pass
    return (config.get("helpdesk_own_email") or config.get("email_address") or "").lower()


def _own_all(own):
    """All addresses that mean 'us': our CC copies of ticket mails must never be read as user replies."""
    return {a.strip().lower() for a in (own, config.get("email_address"), config.get("helpdesk_own_email"))
            if a}


def _save_files(it, tid):
    folder = os.path.join(FILES, str(tid))
    saved = []
    try:
        n = it.Attachments.Count
    except Exception:
        return saved
    for i in range(1, n + 1):
        try:
            a = it.Attachments.Item(i)
            name = re.sub(r'[\\/:*?"<>|]', "_", a.FileName or f"file{i}")
            size = getattr(a, "Size", 0) or 0
            if re.match(r"(?i)^image\d{3}\.(png|jpg|gif)$", name) and size < 25000:
                continue                                   # e-mail signature logos
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, name)
            k = 1
            while os.path.exists(path):
                base, ext = os.path.splitext(name)
                path = os.path.join(folder, f"{base}_{k}{ext}")
                k += 1
            a.SaveAsFile(path)
            saved.append(path)
        except Exception:
            continue
    return saved


def _add_files(tid, paths):
    if not paths:
        return
    t = H.get(tid)
    old = json.loads(t["files"] or "[]") if t and t.get("files") else []
    H._q("UPDATE tickets SET files=? WHERE id=?", (json.dumps(old + paths), int(tid)), commit=True)


def set_gps(tid, gps_text):
    """GPS from the app -> place name (your named places / OpenStreetMap) saved on the ticket."""
    from tools import geo
    g = geo.parse(gps_text)
    if not g:
        return None
    try:
        place = geo.describe(*g)
    except Exception:
        place = f"{g[0]:.5f}, {g[1]:.5f}"
    H._q("UPDATE tickets SET gps=?, place=? WHERE id=?", (gps_text.strip()[:120], place, int(tid)), commit=True)
    return place


def refresh_places():
    """After you name a place: open tickets near it show the new name."""
    from tools import geo
    n = 0
    for t in H.search("all", limit=1000):
        g = geo.parse(t.get("gps") or "")
        if g:
            place = geo.describe(*g, online=False)
            near = geo.nearest_place(g[0], g[1])
            if near and place != t.get("place"):
                H._q("UPDATE tickets SET place=? WHERE id=?", (place, t["id"]), commit=True)
                n += 1
    return n


def files_of(t):
    try:
        return [p for p in json.loads(t.get("files") or "[]") if os.path.exists(p)]
    except Exception:
        return []


# ------------------------------------------------------------------ the automatic "received" reply
def _ack_allowed(addr, own):
    if not config.get("helpdesk_auto_ack", True) or not addr or "@" not in addr:
        return False
    a = addr.lower()
    if a == own or any(x in a for x in ("noreply", "no-reply", "donotreply", "mailer-daemon", "postmaster")):
        return False
    domains = [d.strip().lower().lstrip("@") for d in (config.get("helpdesk_domains") or "").split(",") if d.strip()]
    if not domains and own and "@" in own:
        domains = [own.split("@", 1)[1]]
    if not config.get("helpdesk_ack_outside", False) and domains and a.split("@", 1)[1] not in domains:
        return False
    now = time.time()
    with _lock:                                            # mail-loop protection
        log = [x for x in _ack_log.get(a, []) if now - x < 3600]
        total = sum(1 for v in _ack_log.values() for x in v if now - x < 3600)
        if len(log) >= 5 or total >= 60:
            return False
        _ack_log[a] = log + [now]
    return True


def _ack_text(t):
    hours = H.SLA_HOURS.get(t["priority"], 24)
    target = f"{hours} hours" if hours < 48 else f"{hours // 24} days"
    first = (t["requester"] or "").split(" ")[0] or "colleague"
    team = config.get("helpdesk_team_name") or "IT Support"
    return (f"Dear {first},\n\n"
            f"Your IT request has been received.\n\n"
            f"Ticket number: #{t['id']}\n"
            f"Problem: {t['subject']}\n"
            f"Priority: {t['priority']} (we aim to help within {target})\n\n"
            f"To add information or photos, just reply to this e-mail (keep [Ticket #{t['id']}] in the subject).\n"
            f"Please never send your password.\n\n"
            f"Thank you,\n{team}\n")


def _send_ack(it, t, own):
    """Fixed-text reply only (Rehan's choice). Not available to the AI as a tool."""
    if t.get("acked") or not _ack_allowed(t["email"], own):
        return False
    try:
        r = it.Reply()
        r.Subject = f"[Ticket #{t['id']}] Received: {t['subject'][:80]}"
        r.Body = _ack_text(t) + "\n" + "-" * 40 + "\n" + (r.Body or "")[:3000]
        if own:                                  # keep a copy for the IT manager
            try:
                rcp = r.Recipients.Add(own)
                rcp.Type = 2                     # olCC
                r.Recipients.ResolveAll()
            except Exception:
                pass
        r.Send()
        H._q("UPDATE tickets SET acked=1 WHERE id=?", (t["id"],), commit=True)
        H.add_note(t["id"], f"Automatic 'received' reply sent to {t['email']}.", "SuperAI")
        return True
    except Exception as e:
        H.add_note(t["id"], f"Automatic reply failed: {e}", "SuperAI")
        return False


# ------------------------------------------------------------------ scan
def scan(days=3, ack=True):
    """Look ONLY at [IT-TICKET] / [Ticket #n] e-mails. Returns dict with counts."""
    ol, ns = _outlook_ns()
    own = _own_address(ns)
    inbox = ns.GetDefaultFolder(6)
    since = time.time() - int(days) * 86400
    items = inbox.Items
    items.Sort("[ReceivedTime]", True)                    # newest first, stop at the time limit
    recent = []
    for it in items:
        try:
            when = _plain_ts(it.ReceivedTime)
            if when < since:
                break
            if it.Class == 43:
                recent.append((when, it))
        except Exception:
            continue
        if len(recent) >= 400:
            break
    done = set(config.get("helpdesk_seen_ids") or [])
    out = {"new": 0, "updates": 0, "acks": 0, "tickets": []}
    for received, it in reversed(recent):                  # oldest first -> ticket numbers in order
        try:
            subject = it.Subject or ""
            low = subject.lower()
            m = REPLY_RE.search(subject)
            is_new = TAG.lower() in low and not m
            if not (is_new or m) or any(low.startswith(x) or x in low for x in AUTO_SUBJECT):
                continue
            eid = it.EntryID
            if eid in done:
                continue
            name, addr = _sender(it)
            if (addr or "").lower() in _own_all(own):
                done.add(eid)
                continue                                   # our own "received" replies
            if m and H.get(int(m.group(1))):
                tid = int(m.group(1))
                info, text = parse_body(it.Body or "")
                text = re.split(r"\n-{5,}|\nFrom:|\nVon:|\nOn .* wrote:", text)[0].strip()
                H.add_note(tid, f"Reply from {name or addr}: {text[:2000]}", name or addr)
                rate = re.match(r"^\s*([1-5])\s*(?:/\s*5|stars?|\b)", text or "")
                if rate:                                           # satisfaction rating 1-5
                    H._q("UPDATE tickets SET csat=? WHERE id=?", (int(rate.group(1)), tid), commit=True)
                    H.add_note(tid, f"⭐ User rating: {rate.group(1)}/5", "SuperAI")
                paths = _save_files(it, tid)
                _add_files(tid, paths)
                t = H.get(tid)
                tname = name or addr
                is_tech = any(((x.get("email") or "").lower() == (addr or "").lower()) or
                              ((x.get("name") or "").strip().lower() == (name or "").strip().lower())
                              for x in H.technicians())
                low_t = (text or "").lower()
                notdone = any(w in low_t for w in ("not done", "notdone", "not fixed", "still not", "pending",
                              "cannot", "can't", "unable", "not yet", "باقی", "نہیں ہوا", "نہیں hua", "پینڈنگ"))
                done_hit = (not notdone) and any(w in low_t for w in ("done", "fixed", "completed", "complete",
                              "resolved", "ho gaya", "ہو گیا", "ہوگیا", "ٹھیک", "مکمل", "حل ہو"))
                handled = False
                if is_tech and notdone:
                    H.update(tid, status="In progress")
                    runtime.emit("alert", f"⏳ Ticket #{tid} NOT done yet - {tname}: {text[:150]}")
                    handled = True
                elif is_tech and done_hit:
                    H.update(tid, status="Resolved", solution=(text[:1500] or t.get("solution") or ""))
                    runtime.emit("alert", f"✅ Ticket #{tid} DONE by {tname}: {text[:150]}")
                    handled = True
                if not handled:
                    # Only a real "it is still broken" message reopens a SOLVED ticket. A rating ("5"),
                    # "thanks" or a question about the fix is kept as a note and the ticket stays Resolved.
                    still_bad = any(w in low_t for w in ("not working", "still", "again", "not fixed", "doesn't work",
                                    "does not work", "not solved", "not resolved", "same problem", "problem persists",
                                    "not done", "issue is back", "came back"))
                    if t["status"] == "Waiting for user" or (t["status"] in H.DONE and still_bad and not rate):
                        H.update(tid, status="Open")
                        runtime.emit("alert", f"🎫 Ticket #{tid} re-opened: {tname} says it is still not working")
                    elif t["status"] in H.DONE:
                        runtime.emit("alert", f"💬 Ticket #{tid} (solved): reply from {tname} - kept as a note")
                    else:
                        runtime.emit("alert", f"🎫 Ticket #{tid}: new reply from {tname}"
                                     + (f" (+{len(paths)} file)" if paths else ""))
                out["updates"] += 1
            else:
                info, text = parse_body(it.Body or "")
                cat = info.get("category", "")
                cat = next((c for c in list(H.CATEGORIES) + ["Other"] if c.lower() == cat.lower()), "")
                prio = URG.get((info.get("urgency") or info.get("priority") or "").lower().split(" ")[0], "")
                tid = H.create(_clean_subject(subject), text, requester=info.get("name") or name,
                               email=info.get("email") or addr, dept=info.get("department", ""),
                               priority=prio, category=cat, source="app" if "sent from" in (it.Body or "").lower()
                               else "email", source_id=eid, device=info.get("device") or info.get("computer", ""),
                               created=received, phone=info.get("phone") or info.get("mobile", ""),
                               location=info.get("location") or info.get("office", ""))
                if not tid:
                    done.add(eid)
                    continue
                _add_files(tid, _save_files(it, tid))
                if info.get("gps"):
                    set_gps(tid, info["gps"])
                if info.get("sent to"):                    # employee chose Level 1 (Mani) or Level 2 (Rehan)
                    who = info["sent to"].split(" - ")[0].strip()
                    lvl = info["sent to"].split(" - ", 1)[1].strip() if " - " in info["sent to"] else ""
                    me = (config.get("user_name") or "Rehan").lower()
                    if who and who.lower() != me:
                        H.update(tid, assigned=who)
                        H.notify_assigned(tid)
                    H.add_note(tid, f"Employee sent it to: {info['sent to']}", "SuperAI")
                t = H.get(tid)
                if ack and _send_ack(it, t, own):
                    out["acks"] += 1
                out["new"] += 1
                out["tickets"].append(tid)
                _announce(t)
                try:
                    check_outage(t)
                except Exception as e:
                    runtime.emit("error", f"outage check: {e}")
                _advice_q.put(tid)
            done.add(eid)
        except Exception as e:
            runtime.emit("error", f"ticket inbox: {e}")
            continue
    config.set("helpdesk_seen_ids", list(done)[-3000:])
    config.set("helpdesk_last_scan", time.time())
    return out


def check_outage(t, window_min=90, need=3):
    """Same kind of problem from 3+ people at the same place in a short time -> probably ONE outage."""
    from tools import geo
    since = t["created"] - window_min * 60
    rows = [r for r in H.search("open", limit=500) if r["created"] >= since and r["id"] != t["id"]
            and r["category"] == t["category"]]
    g0 = geo.parse(t.get("gps") or "")
    same = []
    for r in rows:
        g = geo.parse(r.get("gps") or "")
        if g0 and g and geo.distance_m(g0[0], g0[1], g[0], g[1]) <= 1500:
            same.append(r)
        elif t.get("place") and r.get("place") and t["place"].split(" (")[0] == r["place"].split(" (")[0]:
            same.append(r)
        elif t.get("location") and r.get("location") and t["location"].lower() == r["location"].lower():
            same.append(r)
        elif t["category"] in ("Network / Internet", "Email / Outlook", "Microsoft 365 / Teams", "VPN / Remote") \
                and not g0 and not t.get("location"):
            same.append(r)                       # company-wide services: same category is enough
    if len(same) + 1 < need:
        return None
    parent = next((r["parent"] for r in same if r.get("parent")), 0) or min(r["id"] for r in same + [t])
    for r in same + [t]:
        if r["id"] != parent and not r.get("parent"):
            H._q("UPDATE tickets SET parent=? WHERE id=?", (parent, r["id"]), commit=True)
    where = (t.get("place") or "").split(" (")[0] or t.get("location") or "several places"
    n = len(same) + 1
    if n != need and n % 5:                      # alert at 3 users, then every 5 more (no spam)
        H.add_note(parent, f"+ ticket #{t['id']} ({t['requester'] or '-'}) same problem", "SuperAI")
        return parent
    H.update(parent, priority="Critical")
    H.add_note(parent, f"🔴 POSSIBLE OUTAGE: {n} users reported '{t['category']}' at {where} within "
                       f"{window_min} min (tickets " + ", ".join(f"#{r['id']}" for r in same + [t]) + ")", "SuperAI")
    msg = (f"🔴 POSSIBLE OUTAGE: {n} people report {t['category']} at {where} in the last {window_min} min - "
           f"main ticket #{parent}. Fix once, then close the linked tickets together.")
    runtime.emit("alert", msg)
    try:
        from tools import notify
        notify.send(msg)
    except Exception:
        pass
    return parent


def linked(tid):
    return [r for r in H.search("all", limit=1000) if r.get("parent") == int(tid)]


def _announce(t):
    icon = {"Critical": "🔴", "High": "🟠"}.get(t["priority"], "🎫")
    msg = (f"{icon} New ticket #{t['id']} [{t['priority']}] {t['category']}: {t['subject'][:90]} - "
           f"{t['requester'] or t['email']}" + (f", {t['location']}" if t.get("location") else "")
           + (f" · 📍 {t['place']}" if t.get("place") else ""))
    runtime.emit("alert", msg)
    if t["priority"] in ("Critical", "High") or config.get("helpdesk_phone_all", False):
        try:
            from tools import notify
            notify.send(msg + f"\n{(t['details'] or '')[:300]}")
        except Exception:
            pass


# ------------------------------------------------------------------ AI advice (photo + text)
def _img_b64(path, max_side=1280):
    try:
        from PIL import Image
        import io
        im = Image.open(path)
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode()


def look_at_photos(t):
    """Vision model reads the screenshot / photo (error text, lights, cables...)."""
    pics = [p for p in files_of(t) if p.lower().endswith(IMG_EXT) and not p.lower().endswith(".heic")][:3]
    if not pics:
        return ""
    from core.llm import local_eyes
    out = []
    for p in pics:
        try:
            r = local_eyes().chat([{"role": "user", "images": [_img_b64(p)],
                                    "content": "This photo/screenshot was sent by an office employee with an IT "
                                               "problem: " + t["subject"] + ". Describe exactly what you see that "
                                               "matters for IT support. Copy every error message, code and window "
                                               "title word for word. Mention device type, lights, cables, screens. "
                                               "Short."}], temperature=0.1)
            out.append(f"[{os.path.basename(p)}] {r['content'].strip()}")
        except Exception as e:
            out.append(f"[{os.path.basename(p)}] (could not look at it: {e})")
    return "\n".join(out)


SHORTENERS = ("bit.ly", "tinyurl", "t.co/", "goo.gl", "ow.ly", "is.gd", "rebrand.ly", "cutt.ly", "shorturl")


def phishing_check(t):
    """Quick offline checks on links / senders in a reported suspicious e-mail."""
    text = f"{t['subject']}\n{t['details'] or ''}"
    own = (config.get("helpdesk_domains") or (config.get("helpdesk_own_email") or "@").split("@")[1]).split(",")[0].strip()
    urls = re.findall(r"https?://[^\s<>\"')]+", text)
    senders = re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", text)
    flags = []
    base = own.split(".")[0].lower() if own else ""
    for d in set(senders + [re.sub(r"^https?://", "", u).split("/")[0].lower() for u in urls]):
        dl = d.lower()
        if own and dl != own and dl.endswith(own) is False and base and base in dl.replace("-", "").replace(".", ""):
            flags.append(f"LOOK-ALIKE of your domain: {d}")
        if re.match(r"^\d+\.\d+\.\d+\.\d+", dl):
            flags.append(f"link goes to a bare IP address: {d}")
        if any(x in dl for x in ("xn--",)):
            flags.append(f"strange (punycode) domain: {d}")
        if any(dl.endswith(x) for x in (".zip", ".top", ".xyz", ".click", ".cam", ".rest", ".country")):
            flags.append(f"risky domain ending: {d}")
        if any(x in dl for x in ("microsoft", "office365", "outlook", "sharepoint", "docusign", "dhl", "aramex",
                                 "emiratesnbd", "adcb", "fab")) and not any(dl.endswith(x) for x in (
                "microsoft.com", "office.com", "outlook.com", "sharepoint.com", "docusign.net", "dhl.com",
                "aramex.com", "emiratesnbd.com", "adcb.com", "bankfab.com", "live.com", "office365.com")):
            flags.append(f"pretends to be a known brand: {d}")
    for u in urls:
        if any(x in u.lower() for x in SHORTENERS):
            flags.append(f"hidden (short) link: {u[:60]}")
    words = [w for w in ("password", "verify", "suspend", "urgent", "invoice", "payment", "bank details", "gift card",
                         "wire", "login", "expire") if w in text.lower()]
    out = []
    if urls:
        out.append("Links: " + ", ".join(u[:70] for u in urls[:6]))
    if flags:
        out.append("⚠ Red flags: " + "; ".join(dict.fromkeys(flags)))
    if words:
        out.append("Pressure words: " + ", ".join(words))
    out.append("Next: block the sender/domain in Exchange (Tenant Allow/Block list), search who else got it "
               "(Microsoft 365 Defender > Explorer / Content search), reset the password + revoke sessions for "
               "anyone who clicked AND typed a password.")
    return "\n".join(out)


def make_advice(tid):
    t = H.get(tid)
    if not t:
        return ""
    seen = look_at_photos(t)
    sim = H.similar(tid)
    kb = []
    try:
        from memory.db import memory
        kb = memory.search_knowledge(f"{t['subject']} {(t['details'] or '')[:200]}", 4)
    except Exception:
        pass
    ctx = [f"TICKET #{t['id']} | {t['category']} | {t['priority']}",
           f"From: {t['requester']} ({t['dept'] or '-'}, {t.get('location') or '-'}) device: {t['device'] or '-'}",
           f"Subject: {t['subject']}", f"Problem in the user's words:\n{(t['details'] or '')[:3000]}"]
    if seen:
        ctx.append(f"What the attached photos show:\n{seen}")
    phish = phishing_check(t) if t["category"] == "Security" else ""
    if phish:
        ctx.append(f"Automatic phishing checks:\n{phish}")
    try:
        from tools import inventory
        mine, _ = inventory.user_items(t["email"] or t["requester"] or "?")
        if t.get("device"):
            a = inventory.find_asset(t["device"])
            mine = [a] + [x for x in mine if x["id"] != a["id"]] if a else mine
        if mine:
            ctx.append("The user's IT equipment (inventory): " + "; ".join(
                f"{a['tag']} {a['type']} {a['brand'] or ''} {a['model'] or ''} ({inventory.condition_of(a)}, "
                f"bought {a['purchase'] or '?'}, warranty {a['warranty'] or '?'})" for a in mine[:4]))
    except Exception:
        pass
    if sim:
        ctx.append("Similar tickets solved before at this company:\n" +
                   "\n".join(f"- #{s['id']} {s['subject'][:80]} -> {s['solution'][:300]}" for s in sim))
    if kb:
        ctx.append("From SuperAI memory:\n" + "\n".join(f"- {k['topic']}: {k['content'][:300]}" for k in kb))
    prompt = ("\n\n".join(ctx) + "\n\nYou are a senior IT support engineer at a construction company in the UAE "
              "(Windows 10/11, Microsoft 365, Outlook, Teams, Intune, AD, Fortinet, printers, AutoCAD/Revit). "
              "Write ADVICE for the IT manager, short and practical, in this format:\n"
              "**Likely cause:** one or two sentences\n"
              "**Quick fix the user can try:** 1-3 simple steps (or 'none - needs IT')\n"
              "**Steps for the technician:** numbered, quick checks first, then deeper fixes\n"
              "**Priority check:** is the priority right? (Critical/High/Normal/Low and why)\n"
              "**If not fixed:** next step / who to escalate to\n"
              "Use the solved tickets if they match. Never ask for the user's password. No long theory.")
    from core.llm import main_brain
    try:
        r = main_brain().chat([{"role": "system", "content": "You are SuperAI's IT helpdesk expert."},
                               {"role": "user", "content": prompt}], temperature=0.3)
        advice = r["content"].strip()
    except Exception as e:
        advice = f"(AI advice not available: {e})"
    if seen:
        advice += f"\n\n**📷 What I saw in the photos:**\n{seen}"
    if phish:
        advice += f"\n\n**🎣 Phishing checks:**\n{phish}"
    H._q("UPDATE tickets SET advice=?, updated=? WHERE id=?", (advice, time.time(), int(tid)), commit=True)
    return advice


def _advice_worker():
    while True:
        tid = _advice_q.get()
        try:
            runtime.emit("market", f"🧠 Writing advice for ticket #{tid}…")
            make_advice(tid)
            runtime.emit("alert", f"🧠 Advice ready for ticket #{tid} (IT desk > Helpdesk)")
        except Exception as e:
            runtime.emit("error", f"advice #{tid}: {e}")


# ------------------------------------------------------------------ watcher (every 2 minutes)
class Watcher(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="ticket-inbox")
        self.stop = threading.Event()
        self.last = ""

    def run(self):
        threading.Thread(target=_advice_worker, daemon=True, name="ticket-advice").start()
        while not self.stop.is_set():
            if config.get("helpdesk_auto_scan", False):
                try:
                    from core.permissions import permissions
                    if permissions.app_policy("outlook.exe") != "deny":
                        r = scan(days=3)
                        self.last = time.strftime("%H:%M") + f" ok - {r['new']} new, {r['updates']} replies"
                except Exception as e:
                    self.last = time.strftime("%H:%M") + f" error: {e}"
            self.stop.wait(max(60, int(config.get("helpdesk_scan_minutes", 2)) * 60))


def start():
    global watcher
    if watcher is None or not watcher.is_alive():
        watcher = Watcher()
        watcher.start()
    return watcher


def advise_now(tid):
    """Run the advice in the background (UI button)."""
    if watcher is None:
        start()
    _advice_q.put(int(tid))


# ------------------------------------------------------------------ AI tools
@tool("Check the Outlook inbox NOW for new employee tickets ([IT-TICKET] e-mails from the IT Help app) and replies "
      "to tickets. Creates tickets, saves photos, sends the fixed 'received' reply, writes AI advice.")
def tickets_check_inbox():
    from core.permissions import permissions
    permissions.require("email_read", "Look in Outlook for [IT-TICKET] e-mails and ticket replies (only those)")
    start()
    r = scan(days=7)
    return (f"{r['new']} new ticket(s), {r['updates']} repl(y/ies) added, {r['acks']} 'received' replies sent. "
            "AI advice is being written in the background.\n" + H.ticket_list("open"))


@tool("Write (or rewrite) the AI ADVICE for a ticket: looks at the user's photos, similar solved tickets and memory, "
      "then gives likely cause, quick user fix, technician steps.",
      {"ticket_id": ("integer", "ticket number")}, required=["ticket_id"])
def ticket_advice(ticket_id):
    return make_advice(int(ticket_id)) or "No such ticket."
