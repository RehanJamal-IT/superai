"""
GOOGLE DRIVE BACKUP of the laptop SuperAI + the PHONE VIEW.

Everything you save in SuperAI (tickets + photos, inventory, software licences, handovers, checklists, monitor,
chat + task history, career, memory, scripts, reports, settings) goes to YOUR Google Drive, folder "SuperAI Backup":
  * superai_laptop_backup.zip  - full backup (restore on a new / repaired laptop)
  * superai_laptop_view.json   - small summary the SuperAI PHONE app reads (tickets, inventory, licences, network,
                                 checklists, laptop chats) so you see the same on your phone.
Automatic: the phone view within ~1 minute of any change, the full zip every 2 hours (and when you close SuperAI) -
or press "☁ Backup now". Handovers / returns (with signature) and ticket updates done in the PHONE app arrive in
"superai_phone_actions.json" and are applied here automatically (laptop must be on with SuperAI open).
Secrets are NOT uploaded: API keys, Telegram token, Microsoft / Google sign-in tokens stay only on this laptop.
Same Google sign-in as Phone sync (permission drive.file: SuperAI sees only its own files in your Drive).
"""
import datetime as dt
import io
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile

import requests

from core.config import config, DATA_DIR, ROOT
from core.runtime import runtime
from tools.registry import tool

FOLDER = "SuperAI Backup"
ZIP_NAME = "superai_laptop_backup.zip"
VIEW_NAME = "superai_laptop_view.json"
RESTORE_DIR = os.path.join(DATA_DIR, "restore")
SECRET_KEYS = ("token", "api_key", "password", "secret", "app_password", "refresh", "client_file", "telegram_chat_id",
               "telegram_pending", "helpdesk_seen_ids", "sched_done")
SKIP_FILES = ("m365_token.json", "google_token.json", "google_desktop_client.json")
MAX_PHOTOS_MB = 300
_lock = threading.Lock()
watcher = None
last_result = {"text": ""}


# ------------------------------------------------------------------ Drive helpers (same login as phone sync)
def _token():
    from tools import phone_sync
    return phone_sync._token()


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


def _find(tok, q):
    r = requests.get("https://www.googleapis.com/drive/v3/files", headers=_h(tok),
                     params={"q": q, "spaces": "drive", "fields": "files(id,name,modifiedTime,size)"}, timeout=30)
    r.raise_for_status()
    f = r.json().get("files", [])
    return f[0] if f else None


def _folder(tok):
    f = _find(tok, f"name='{FOLDER}' and mimeType='application/vnd.google-apps.folder' and trashed=false")
    if f:
        return f["id"]
    r = requests.post("https://www.googleapis.com/drive/v3/files?fields=id", headers=_h(tok),
                      json={"name": FOLDER, "mimeType": "application/vnd.google-apps.folder"}, timeout=30)
    r.raise_for_status()
    return r.json()["id"]


def upload(name, data, mime):
    """Create or replace a file in 'SuperAI Backup' (resumable upload - works for big zips too)."""
    tok = _token()
    folder = _folder(tok)
    old = _find(tok, f"name='{name}' and '{folder}' in parents and trashed=false")
    if old:
        url = f"https://www.googleapis.com/upload/drive/v3/files/{old['id']}?uploadType=resumable"
        r = requests.patch(url, headers={**_h(tok), "X-Upload-Content-Type": mime}, json={}, timeout=30)
    else:
        url = "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable"
        r = requests.post(url, headers={**_h(tok), "X-Upload-Content-Type": mime},
                          json={"name": name, "parents": [folder], "mimeType": mime}, timeout=30)
    r.raise_for_status()
    loc = r.headers["Location"]
    r = requests.put(loc, data=data, headers={"Content-Type": mime}, timeout=600)
    r.raise_for_status()
    return r.json().get("id")


def download(name):
    tok = _token()
    folder = _find(tok, f"name='{FOLDER}' and mimeType='application/vnd.google-apps.folder' and trashed=false")
    if not folder:
        return None, None
    f = _find(tok, f"name='{name}' and '{folder['id']}' in parents and trashed=false")
    if not f:
        return None, None
    r = requests.get(f"https://www.googleapis.com/drive/v3/files/{f['id']}?alt=media", headers=_h(tok), timeout=600)
    r.raise_for_status()
    return r.content, f.get("modifiedTime")


# ------------------------------------------------------------------ full backup zip
def _clean_config():
    def clean(d):
        if isinstance(d, dict):
            return {k: clean(v) for k, v in d.items() if not any(s in k.lower() for s in SECRET_KEYS)}
        return d
    return clean(dict(config.data))


def _db_copy(path):
    """Consistent copy of a SQLite database even while SuperAI is using it."""
    tmp = tempfile.mktemp(suffix=".db")
    src = sqlite3.connect(path)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return tmp


def make_zip():
    buf = io.BytesIO()
    photos = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(DATA_DIR)):
            p = os.path.join(DATA_DIR, name)
            if name.endswith(".db") and os.path.isfile(p):
                tmp = _db_copy(p)
                z.write(tmp, f"data/{name}")
                os.remove(tmp)
            elif name.endswith(".json") and os.path.isfile(p) and name not in SKIP_FILES:
                z.write(p, f"data/{name}")
        for sub in ("scripts", "reports", "tickets", "applications", "phone"):
            base = os.path.join(DATA_DIR, sub)
            for root, _, files in os.walk(base):
                for f in files:
                    p = os.path.join(root, f)
                    if sub == "tickets":
                        photos += os.path.getsize(p)
                        if photos > MAX_PHOTOS_MB * 1e6:
                            continue
                    z.write(p, "data/" + os.path.relpath(p, DATA_DIR).replace("\\", "/"))
        z.writestr("config_no_secrets.json", json.dumps(_clean_config(), indent=1, ensure_ascii=False, default=str))
        z.writestr("README.txt", f"SuperAI laptop backup {dt.datetime.now():%Y-%m-%d %H:%M}. Restore: SuperAI > IT desk "
                                 f"> Connections > Restore from Google Drive (then restart). API keys / sign-ins are not "
                                 f"inside - sign in again after restoring.")
    return buf.getvalue()


# ------------------------------------------------------------------ phone view (small JSON)
def make_view():
    v = {"app": "SuperAI laptop", "time": int(time.time() * 1000), "user": config.get("user_name", "Rehan")}
    try:
        from tools import helpdesk as H
        st = H.stats()
        v["helpdesk"] = {k: st[k] for k in ("total", "closed", "open_now", "overdue_now", "avg_hours", "sla_pct", "csat")}
        rows = H.search("open", limit=300) + [t for t in H.search("all", limit=200) if t["status"] in H.DONE][:60]
        v["tickets"] = [{"id": t["id"], "subject": t["subject"], "status": t["status"], "priority": t["priority"],
                         "category": t["category"], "requester": t["requester"], "email": t["email"],
                         "phone": t.get("phone"), "place": t.get("place") or t.get("location"),
                         "assigned": t["assigned"], "created": int(t["created"] * 1000), "due": int(t["due"] * 1000),
                         "details": (t["details"] or "")[:1500], "advice": (t.get("advice") or "")[:2500],
                         "solution": t["solution"], "parent": t.get("parent") or 0} for t in rows]
    except Exception as e:
        v["tickets_error"] = str(e)
    try:
        from tools import inventory as I
        s = I.summary()
        v["inventory_summary"] = [{"type": k, **val} for k, val in s["by_type"]]
        v["assets"] = [{"tag": a["tag"], "type": a["type"], "brand": a["brand"], "model": a["model"],
                        "serial": a["serial"], "name": a["name"], "status": a["status"], "user": a["user"],
                        "email": a["email"], "dept": a["dept"], "location": a["location"], "since": a["since"],
                        "purchase": a["purchase"], "warranty": a["warranty"], "condition": I.condition_of(a),
                        "software": ", ".join(x["name"] for x in I.asset_software(a["id"])),
                        "holder_type": a.get("holder_type") or "", "company": a.get("company") or "",
                        "return_due": a.get("return_due") or ""} for a in I.assets()]
        people = {}
        for a in I.assets():
            if a["user"]:
                people[a["user"].lower()] = {"name": a["user"], "email": a["email"], "dept": a["dept"],
                                             "emp_id": a.get("emp_id") or "", "mobile": a.get("mobile") or "",
                                             "job": a.get("job") or "", "location": a["location"]}
        for p in I.people():                          # staff directory (Microsoft 365 list)
            people.setdefault(p["name"].lower(), {"name": p["name"], "email": p["email"], "dept": p["project"] or "",
                                                  "emp_id": "", "mobile": "", "job": "", "location": p["project"] or ""})
        v["people"] = list(people.values())
        v["software"] = [{"name": x["name"], "kind": x["kind"], "seats": x["seats"], "used": x["used"],
                          "installed": x["installed"], "expiry": x["expiry"], "days_left": x["days_left"],
                          "portal": x["portal"]} for x in I.software_list()]
    except Exception as e:
        v["inventory_error"] = str(e)
    try:
        from tools import monitor as M
        v["network"] = [{"name": t["name"], "site": t["site"], "host": t["host"], "state": t["state"],
                         "since": int((t["since"] or 0) * 1000), "uptime": M.uptime(t["id"])} for t in M.targets()]
    except Exception:
        pass
    try:
        from tools import checklists as C
        v["checklists"] = [{"id": c["id"], "kind": c["kind"], "person": c["person"], "day": c["day"],
                            "items": [{"text": i["text"], "done": i["done"]} for i in c["items"]]}
                           for c in C.all_lists(True)]
    except Exception:
        pass
    try:
        from core import history as HI
        chats = []
        for s in HI.list_sessions(limit=60):
            if s["source"] == "android":
                continue                      # the phone already has its own chats
            msgs = HI.messages(s["id"])[-40:]
            chats.append({"id": s["id"], "title": s["title"], "source": s["source"], "updated": int(s["updated"] * 1000),
                          "messages": [{"u": m["role"] == "user", "t": m["text"][:4000], "ts": int(m["ts"] * 1000)}
                                       for m in msgs]})
        v["laptop_chats"] = chats
    except Exception:
        pass
    applied = config.get("phone_applied") or {}
    v["applied"] = dict(list(applied.items())[-300:])          # phone removes these from its queue
    return json.dumps(v, ensure_ascii=False, default=str)


# ------------------------------------------------------------------ actions done on the PHONE -> laptop
PHONE_ACTIONS = "superai_phone_actions.json"


def _sig_from_b64(hid, b64):
    import base64
    from tools import inventory as I
    if b64:
        try:
            I.save_signature(hid, base64.b64decode(b64.split(",")[-1]))
        except Exception:
            pass


def apply_action(a):
    """One phone action -> laptop database. Returns 'ok ...' or 'error: ...'."""
    from tools import inventory as I, helpdesk as H
    kind = a.get("kind")
    if kind in ("handover", "return"):
        asset = I.find_asset(a["tag"]) if a.get("tag") else None
        n = a.get("new_asset") or {}
        if not asset and kind == "handover" and (n.get("serial") or n.get("model")):
            asset = I.find_asset(n["serial"]) if n.get("serial") else None     # maybe it is already in the list
            if not asset:                                                      # new device typed on the phone
                f = {k: v for k, v in n.items() if k in I.A_COLS and v}
                f["status"] = "In stock"
                asset = I.get_asset(I.add_asset(**f))
        if not asset:
            return f"error: asset {a.get('tag') or n.get('serial')} not found on the laptop"
        if kind == "handover":
            if asset["status"] == "Assigned" and asset["user"] and asset["user"].lower() != a.get("user", "").lower():
                I.return_asset(asset["id"], note=f"auto-return before phone handover to {a.get('user')}", form=False)
            sw_names = [x.lower() for x in a.get("software") or []]
            ids = [s["id"] for s in I.software_list() if s["name"].lower() in sw_names]
            hid = I.handover(asset["id"], a.get("user", ""), a.get("email", ""), a.get("dept", ""), a.get("location", ""),
                             ids, (a.get("note") or "") + " (done on phone)", a.get("date"), form=False,
                             emp_id=a.get("emp_id", ""), mobile=a.get("mobile", ""), job=a.get("job", ""),
                             accessories=a.get("accessories", ""), return_hid=True,
                             holder_type=a.get("holder_type") or "METAC Staff", company=a.get("company", ""),
                             return_due=a.get("return_due", ""))
        else:
            if asset["status"] != "Assigned":
                return f"error: {asset['tag']} is not with a user ({asset['status']})"
            hid = I.return_asset(asset["id"], a.get("condition", ""), (a.get("note") or "") + " (done on phone)",
                                 a.get("date"), form=False, accessories=a.get("accessories", ""), return_hid=True)
        _sig_from_b64(hid, a.get("signature"))
        runtime.emit("alert", f"📱 Phone: {kind} {asset['tag']} {a.get('user') or asset['user'] or ''} - form "
                              f"{I.get_hist(hid)['form_no']} ready to print (IT desk > Inventory > 🖨)")
        return f"ok {I.get_hist(hid)['form_no']}"
    if kind == "ticket":
        t = H.get(int(a.get("ticket") or 0))
        if not t:
            return f"error: ticket #{a.get('ticket')} not found"
        if a.get("note"):
            H.add_note(t["id"], a["note"] + " (phone)")
        before = t["assigned"] or ""
        H.update(t["id"], status=a.get("status") or "", assigned=a.get("assigned") or "", solution=a.get("solution") or "")
        if a.get("assigned") and a["assigned"].lower() != before.lower():
            H.notify_assigned(t["id"])
        runtime.emit("alert", f"📱 Phone: ticket #{t['id']} updated")
        return "ok"
    if kind == "asset":
        f = {k: v for k, v in (a.get("fields") or {}).items() if k in I.A_COLS}
        old = I.find_asset(f.get("serial") or f.get("tag") or "") if (f.get("serial") or f.get("tag")) else None
        if old:
            I.update_asset(old["id"], **f)
            return f"ok updated {old['tag']}"
        aid = I.add_asset(**f)
        return f"ok added {I.get_asset(aid)['tag']}"
    return f"error: unknown action {kind}"


def pull_phone_actions(force=False):
    """Download the phone's queue (only if it changed) and apply new actions. Returns how many were applied."""
    tok = _token()
    folder = _find(tok, f"name='{FOLDER}' and mimeType='application/vnd.google-apps.folder' and trashed=false")
    if not folder:
        return 0
    f = _find(tok, f"name='{PHONE_ACTIONS}' and '{folder['id']}' in parents and trashed=false")
    if not f or (not force and f.get("modifiedTime") == config.get("phone_actions_mtime")):
        return 0
    r = requests.get(f"https://www.googleapis.com/drive/v3/files/{f['id']}?alt=media", headers=_h(tok), timeout=60)
    r.raise_for_status()
    queue = r.json().get("actions", [])
    applied = dict(config.get("phone_applied") or {})
    n = 0
    for a in sorted(queue, key=lambda x: x.get("time", 0)):
        aid = str(a.get("id"))
        if not aid or aid in applied:
            continue
        try:
            applied[aid] = apply_action(a)
        except Exception as e:
            applied[aid] = f"error: {e}"
        n += 1
    if n:
        config.set("phone_applied", dict(list(applied.items())[-500:]))
    config.set("phone_actions_mtime", f.get("modifiedTime"))
    return n


# ------------------------------------------------------------------ run
def _stamp():
    """Fingerprint of everything that can change."""
    n = 0.0
    for root, _, files in os.walk(DATA_DIR):
        if RESTORE_DIR in root:
            continue
        for f in files:
            try:
                n += os.path.getmtime(os.path.join(root, f))
            except OSError:
                pass
    return round(n, 1)


def backup_now(full=True):
    with _lock:
        t0 = time.time()
        view = make_view().encode("utf-8")
        upload(VIEW_NAME, view, "application/json")
        size = 0
        if full:
            z = make_zip()
            size = len(z)
            upload(ZIP_NAME, z, "application/zip")
            config.set("cloud_last_full", time.time())
        config.set("cloud_last", time.time())
        config.set("cloud_stamp", _stamp())
        last_result["text"] = (f"✓ Google Drive {dt.datetime.now():%H:%M} - phone view {len(view) // 1024} KB"
                               + (f", full backup {size / 1e6:.1f} MB" if full else "") + f" ({time.time() - t0:.0f}s)")
        return last_result["text"]


def signed_in():
    return os.path.exists(os.path.join(DATA_DIR, "google_token.json"))


class Watcher(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="cloud-backup")
        self.stop = threading.Event()

    def run(self):
        """Every minute: apply what was done on the phone, and if anything changed upload the phone view (small,
        so the phone is up to date within ~1-2 minutes). The full backup zip at most every 2 hours."""
        self.stop.wait(20)
        while not self.stop.is_set():
            if config.get("cloud_auto", True) and signed_in():
                try:
                    pull_phone_actions()
                except Exception as e:
                    runtime.emit("error", f"phone actions: {e}")
                try:
                    if _stamp() != config.get("cloud_stamp"):
                        full = time.time() - (config.get("cloud_last_full") or 0) > 2 * 3600
                        backup_now(full=full)
                except Exception as e:
                    last_result["text"] = f"⚠ Drive backup: {e}"
                    runtime.emit("error", f"Google Drive backup: {e}")
            self.stop.wait(60)


def start():
    global watcher
    if watcher is None or not watcher.is_alive():
        watcher = Watcher()
        watcher.start()
    return watcher


def on_close():
    """SuperAI closing: quick backup if something changed (max ~20 s)."""
    if config.get("cloud_auto", True) and signed_in() and _stamp() != config.get("cloud_stamp"):
        t = threading.Thread(target=lambda: backup_now(full=True), daemon=True)
        t.start()
        t.join(25)


# ------------------------------------------------------------------ restore (applied at the next start)
def download_for_restore():
    data, when = download(ZIP_NAME)
    if not data:
        raise RuntimeError("No laptop backup found in Google Drive yet.")
    os.makedirs(RESTORE_DIR, exist_ok=True)
    with open(os.path.join(RESTORE_DIR, "pending.zip"), "wb") as f:
        f.write(data)
    return when


def apply_pending():
    """Called by main.py BEFORE anything opens the databases."""
    pz = os.path.join(RESTORE_DIR, "pending.zip")
    if not os.path.exists(pz):
        return None
    keep = os.path.join(DATA_DIR, f"before_restore_{dt.datetime.now():%Y%m%d_%H%M}")
    os.makedirs(keep, exist_ok=True)
    with zipfile.ZipFile(pz) as z:
        for n in z.namelist():
            if not n.startswith("data/") or ".." in n:
                continue
            target = os.path.join(ROOT, *n.split("/"))
            if os.path.exists(target) and os.path.isfile(target):
                os.makedirs(os.path.dirname(os.path.join(keep, os.path.relpath(target, DATA_DIR))), exist_ok=True)
                shutil.copy2(target, os.path.join(keep, os.path.relpath(target, DATA_DIR)))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(n) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    os.replace(pz, os.path.join(RESTORE_DIR, f"applied_{dt.datetime.now():%Y%m%d_%H%M}.zip"))
    return keep


@tool("Back up ALL SuperAI data to Google Drive now (tickets, inventory, licences, history, memory...) and update "
      "the phone view.")
def drive_backup_now():
    return backup_now(full=True)
