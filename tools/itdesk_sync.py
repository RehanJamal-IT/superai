"""
SHARED IT DESK on Google Drive  -  the SAME IT desk data on Windows SuperAI, Mac SuperAI and any new computer.

Google Drive folder "SuperAI IT Desk":
    itdesk_workspace.json        which IT desk this is (id, name, created on / by)
    devices/device_<id>.json     one file PER COMPUTER with all IT desk records as that computer has them.
                                 A computer only ever writes its OWN file -> two computers can never overwrite
                                 each other. Everybody reads all files; for every record the newest version wins.
    files/                       ticket photos, handover signatures, contract PDFs, vendor files
                                 (Drive file name = "tickets/4/photo.jpg" ...)
    Archive/                     old IT desks as Excel (+ the raw files) when you press "Start new"

Records: tickets + notes, assets + history, software licences + assignments, staff, contracts, company profiles,
checklists, network targets, remote PCs / sessions. Every record has "_uid" (same record on every computer),
"_mod" (time of last change, ms) and "_by" (computer). Deleted = {"_uid", "_mod", "_deleted": true}.

New computer: install SuperAI, sign in to Google -> SuperAI finds the IT desk and asks:
    "Use old data" -> everything is downloaded (what this computer already had is added, no duplicates)
    "Start new"    -> old data is saved as Excel in Drive > SuperAI IT Desk > Archive, then a new empty IT desk.
Same Google sign-in as Phone sync / Drive backup (scope drive.file). The Mac SuperAI must use an OAuth client of the
SAME Google Cloud project (superai-510509) - format details for the Mac: MacPort\\ITDESK_SYNC_SPEC.md
"""
import datetime as dt
import hashlib
import io
import json
import os
import platform
import re
import sqlite3
import threading
import time
import uuid

import requests

from core.config import config, DATA_DIR
from core.runtime import runtime

FOLDER = "SuperAI IT Desk"
WS_FILE = "itdesk_workspace.json"
DEVICES_FOLDER = "devices"
FILES_FOLDER = "files"
ARCHIVE_FOLDER = "Archive"
FORMAT = 1
FILE_DIRS = ("tickets", "signatures", "contracts", "vendors")
MAX_FILE_MB = 60
DEVICE = f"Windows {os.environ.get('COMPUTERNAME') or platform.node()}"
API = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# key in the shared files -> local table.  Parents BEFORE children.
#   natural : columns that identify the same record on two computers that were never synced before
#   fks     : column -> table key it points to (shared as "<col>_uid")
#   paths   : columns holding file paths (shared as "{DATA}/tickets/4/x.jpg")
#   skip    : machine-only columns (not shared)
TABLES = [
    ("tickets", dict(db="helpdesk.db", table="tickets", pk="id", natural=[["source_id"], ["created", "subject"]],
                     fks={"parent": "tickets"}, paths=["files"])),
    ("ticket_notes", dict(db="helpdesk.db", table="notes", pk="id", natural=[["ticket_id", "time", "text"]],
                          fks={"ticket_id": "tickets"})),
    ("assets", dict(db="inventory.db", table="assets", pk="id", natural=[["serial"], ["tag"]])),
    ("software", dict(db="inventory.db", table="software", pk="id", natural=[["name"]])),
    ("asset_history", dict(db="inventory.db", table="history", pk="id", natural=[["asset_id", "time", "action"]],
                           fks={"asset_id": "assets"}, paths=["sig"])),
    ("software_assign", dict(db="inventory.db", table="sw_assign", pk="id",
                             natural=[["software_id", "asset_id", "given"]],
                             fks={"software_id": "software", "asset_id": "assets"})),
    ("people", dict(db="inventory.db", table="people", pk="email", natural=[["email"]])),
    ("contracts", dict(db="contracts.db", table="contract", pk="id",
                       natural=[["source_id"], ["provider", "account", "name"]], paths=["files"])),
    ("vendors", dict(db="vendors.db", table="vendor", pk="id", natural=[["source_id"], ["company", "subject"]],
                     paths=["folder", "files"])),
    ("checklists", dict(db="checklists.db", table="lists", pk="id", natural=[["kind", "person", "day"]])),
    ("network_targets", dict(db="monitor.db", table="targets", pk="id", natural=[["host", "port"]],
                             skip=["state", "since", "fails", "last_ms", "last_check"])),
    ("remote_pcs", dict(db="remote.db", table="pc", pk="id", natural=[["name"]])),
    ("remote_sessions", dict(db="remote.db", table="session", pk="id", natural=[["pc", "started"]])),
]
LABELS = {"tickets": "Tickets", "ticket_notes": "Ticket notes", "assets": "Assets", "software": "Software licences",
          "asset_history": "Asset history", "software_assign": "Software assigned", "people": "Staff",
          "contracts": "Contracts", "vendors": "Company profiles", "checklists": "Checklists",
          "network_targets": "Network", "remote_pcs": "Remote PCs", "remote_sessions": "Remote sessions"}
TIME_COLS = {"created", "updated", "due", "closed", "time", "received", "since", "last_check", "_mod"}

_lock = threading.RLock()
state = {"text": "", "need": "", "last": 0.0}
watcher = None
_tables_ready = False
_cache = {}            # Drive file id -> (modifiedTime, parsed json)


# =========================================================================== small helpers
def signed_in():
    return os.path.exists(os.path.join(DATA_DIR, "google_token.json"))


def _now_ms():
    return int(time.time() * 1000)


def _sdb():
    con = sqlite3.connect(os.path.join(DATA_DIR, "itdesk_sync.db"), timeout=30)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS map(tkey TEXT, uid TEXT, local_id TEXT, lhash TEXT, mod INTEGER, PRIMARY KEY(tkey, uid));
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);""")
    return con


def meta_get(k, default=""):
    con = _sdb()
    r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    con.close()
    return r[0] if r else default


def meta_set(k, v):
    con = _sdb()
    con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, "" if v is None else str(v)))
    con.commit()
    con.close()


def device_id():
    """This computer's own file name on Drive. A restored backup on ANOTHER computer gets a new id (never two
    computers writing the same file)."""
    d = meta_get("device_id")
    host = os.environ.get("COMPUTERNAME") or platform.node()
    if not d or meta_get("device_host") != host:
        d = uuid.uuid4().hex[:12]
        meta_set("device_id", d)
        meta_set("device_host", host)
        meta_set("others_sig", "")
    return d


def _ensure_tables():
    """Let every IT module create its tables (and run its own upgrades) before we read / write them."""
    global _tables_ready
    if _tables_ready:
        return
    import importlib
    for mod in ("tools.helpdesk", "tools.inventory", "tools.contracts", "tools.vendors", "tools.checklists",
                "tools.monitor", "ui.remote_support"):
        try:
            c = importlib.import_module(mod)._db()
            try:
                c.close()
            except Exception:
                pass
        except Exception:
            pass
    _tables_ready = True


def _ldb(spec):
    return sqlite3.connect(os.path.join(DATA_DIR, spec["db"]), timeout=30)


def _cols(con, table):
    return [r[1] for r in con.execute(f"PRAGMA table_info([{table}])")]


def _local_rows(con, spec):
    cols = _cols(con, spec["table"])
    rows = {}
    if cols:
        for r in con.execute(f"SELECT * FROM [{spec['table']}]"):
            d = dict(zip(cols, r))
            rows[str(d[spec["pk"]])] = d
    return cols, rows


def _pkv(spec, local_id):
    return int(local_id) if spec["pk"] == "id" else local_id


# ---------------------------------------------------------------- file paths  <->  "{DATA}/tickets/4/x.jpg"
_PATH_RE = re.compile(r"[\\/]data[\\/]((?:%s)[\\/].*)$" % "|".join(FILE_DIRS), re.I)


def _p2share(p):
    if not isinstance(p, str) or not p or p.startswith("{DATA}/"):
        return p
    m = _PATH_RE.search(p)
    return "{DATA}/" + m.group(1).replace("\\", "/") if m else p


def _p2local(p):
    if isinstance(p, str) and p.startswith("{DATA}/"):
        return os.path.join(DATA_DIR, *p[7:].split("/"))
    return p


def _conv_paths(v, fn):
    if not isinstance(v, str) or not v:
        return v
    s = v.strip()
    if s.startswith("["):
        try:
            lst = json.loads(s)
            if isinstance(lst, list):
                return json.dumps([fn(x) for x in lst], ensure_ascii=False)
        except Exception:
            pass
    if "||" in v:
        return "||".join(fn(x) for x in v.split("||"))
    return fn(v)


# =========================================================================== uid map
class Maps:
    """uid <-> local row, hash of the local row at the last sync and the _mod of that version."""

    def __init__(self):
        self.by_uid = {k: {} for k, _ in TABLES}      # tkey -> uid -> [local_id or "", lhash, mod]
        self.by_local = {k: {} for k, _ in TABLES}    # tkey -> local_id -> uid
        con = _sdb()
        for tkey, uid, lid, lh, mod in con.execute("SELECT tkey,uid,local_id,lhash,mod FROM map"):
            if tkey in self.by_uid:
                self.by_uid[tkey][uid] = [lid or "", lh, mod or 0]
                if lid:
                    self.by_local[tkey][lid] = uid
        con.close()

    def uid(self, tkey, local_id):
        return self.by_local[tkey].get(str(local_id), "") if local_id not in (None, "", 0) else ""

    def local(self, tkey, uid):
        e = self.by_uid[tkey].get(uid)
        return e[0] if e and e[0] else None

    def put(self, tkey, uid, local_id, lhash, mod):
        old = self.by_uid[tkey].get(uid)
        if old and old[0] and old[0] != str(local_id or ""):
            self.by_local[tkey].pop(old[0], None)
        self.by_uid[tkey][uid] = [str(local_id or ""), lhash, mod or 0]
        if local_id:
            self.by_local[tkey][str(local_id)] = uid

    def drop(self, tkey, uid):
        e = self.by_uid[tkey].pop(uid, None)
        if e and e[0]:
            self.by_local[tkey].pop(e[0], None)

    def save(self):
        con = _sdb()
        con.execute("DELETE FROM map")
        con.executemany("INSERT INTO map VALUES(?,?,?,?,?)",
                        [(t, u, e[0], e[1], e[2]) for t, d in self.by_uid.items() for u, e in d.items()])
        con.commit()
        con.close()


def clear_map():
    con = _sdb()
    con.execute("DELETE FROM map")
    con.commit()
    con.close()


# =========================================================================== record conversion
def _to_shared(spec, row, maps):
    d = {}
    fks = spec.get("fks", {})
    for c, v in row.items():
        if c in spec.get("skip", ()):
            continue
        if c in spec.get("paths", ()):
            v = _conv_paths(v, _p2share)
        d[c] = v
        if c in fks:
            d[c + "_uid"] = maps.uid(fks[c], v)
    return d


def _hash(spec, d):
    fks = spec.get("fks", {})
    items = {k: v for k, v in d.items()
             if not k.startswith("_") and k not in fks and k not in spec.get("skip", ())
             and not (k == "id" and spec["pk"] == "id")}
    return hashlib.sha1(json.dumps(items, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _nat_keys(spec, d):
    keys = []
    fks = spec.get("fks", {})
    for combo in spec.get("natural", []):
        vals = []
        for c in combo:
            v = d.get(c + "_uid") if c in fks else d.get(c)
            if v in (None, "", 0):
                vals = None
                break
            vals.append(str(v).strip().lower())
        if vals:
            keys.append("|".join(combo) + "=" + "\x1f".join(vals))
    return keys


def _write_local(con, spec, cols, local_id, shared, maps, pending):
    """Insert (local_id None) or update a local row from a shared record. Returns the local id (str)."""
    vals, unresolved = {}, []
    fks = spec.get("fks", {})
    pk = spec["pk"]
    for c in cols:
        if (c == pk and pk == "id") or c in spec.get("skip", ()):
            continue
        if c in fks:
            u = shared.get(c + "_uid")
            if u:
                lid = maps.local(fks[c], u)
                if lid is None:
                    unresolved.append((c, u))
                    v = 0
                else:
                    v = int(lid) if str(lid).lstrip("-").isdigit() else lid
            elif c in shared:
                v = 0 if shared.get(c) in (None, "") else shared.get(c)
            else:
                continue
        else:
            if c not in shared:
                continue
            v = shared.get(c)
            if c in spec.get("paths", ()):
                v = _conv_paths(v, _p2local)
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        vals[c] = v
    t = spec["table"]
    if local_id is None:
        if pk == "id":
            sid = shared.get("id")
            if isinstance(sid, int) and sid > 0 and not con.execute(f"SELECT 1 FROM [{t}] WHERE id=?", (sid,)).fetchone():
                vals["id"] = sid                              # same ticket / asset number as on the other computer
        names = ",".join(f"[{c}]" for c in vals)
        cur = con.execute(f"INSERT INTO [{t}]({names}) VALUES({','.join('?' * len(vals))})", list(vals.values()))
        new_id = str(vals["id"]) if "id" in vals else (str(cur.lastrowid) if pk == "id" else str(vals.get(pk)))
    else:
        if vals:
            con.execute(f"UPDATE [{t}] SET {','.join(f'[{c}]=?' for c in vals)} WHERE [{pk}]=?",
                        list(vals.values()) + [_pkv(spec, local_id)])
        new_id = str(vals.get(pk, local_id)) if pk != "id" else str(local_id)
    for c, u in unresolved:
        pending.append((spec, new_id, c, u))
    return new_id


def _read_one(con, spec, cols, local_id):
    r = con.execute(f"SELECT * FROM [{spec['table']}] WHERE [{spec['pk']}]=?", (_pkv(spec, local_id),)).fetchone()
    return dict(zip(cols, r)) if r else None


# =========================================================================== MERGE
def _best_of(device_files):
    """All computers' files -> newest version of every record:  {tkey: {uid: record}}"""
    best = {k: {} for k, _ in TABLES}
    for f in device_files:
        dev = f.get("device")
        for tkey, recs in (f.get("rows") or {}).items():
            b = best.setdefault(tkey, {})
            for uid, r in recs.items():
                m, o = r.get("_mod") or 0, b.get(uid)
                om = (o.get("_mod") or 0) if o else -1
                # newest wins; same version on two computers -> the copy of the computer that made the change
                if m > om or (m == om and r.get("_by") == dev):
                    b[uid] = r
    return best


def _renumber_tickets(best, maps):
    """Same ticket number on every computer. Two computers made a ticket with the same number at the same time ->
    the older ticket keeps the number, the newer one gets the next free number (every computer decides the same)."""
    spec = dict(TABLES)["tickets"]
    con = _ldb(spec)
    try:
        cols, local = _local_rows(con, spec)
        items = []
        for uid, (lid, h, mod) in maps.by_uid["tickets"].items():
            if not lid or lid not in local:
                continue
            r = best.get("tickets", {}).get(uid)
            want = r.get("id") if r and isinstance(r.get("id"), int) and r.get("id") > 0 else int(lid)
            items.append((local[lid].get("created") or 0, uid, want, int(lid)))
        items.sort()
        taken, top, canon = set(), max([w for _, _, w, _ in items] + [0]), {}
        for _, uid, want, _ in items:
            if want in taken:
                top += 1
                want = top
            taken.add(want)
            canon[uid] = want
        moves = [(uid, old, canon[uid]) for _, uid, _, old in items if canon[uid] != old]
        if not moves:
            return 0
        for step in ((lambda o, n: (o, -n)), (lambda o, n: (-n, n))):       # via temporary ids: no clashes
            for uid, old, new in moves:
                a, b = step(old, new)
                con.execute("UPDATE tickets SET id=? WHERE id=?", (b, a))
                con.execute("UPDATE notes SET ticket_id=? WHERE ticket_id=?", (b, a))
                con.execute("UPDATE tickets SET parent=? WHERE parent=?", (b, a))
        con.commit()
        for uid, old, new in moves:
            e = maps.by_uid["tickets"][uid]
            maps.put("tickets", uid, str(new), e[1], e[2])
        return len(moves)
    finally:
        con.close()


def _merge(best):
    """1) find what changed on THIS computer, 2) take newer records from the other computers,
    3) return this computer's full record set for its own Drive file.  Returns (rows, changed, received, errors)."""
    _ensure_tables()
    maps = Maps()
    now = _now_ms()
    changed = received = 0
    errors, pending = [], []

    # ---- 1) local changes -> new _mod
    for tkey, spec in TABLES:
        con = _ldb(spec)
        try:
            cols, local = _local_rows(con, spec)
        finally:
            con.close()
        if not cols:
            continue
        mapped_live = [u for u, e in maps.by_uid[tkey].items() if e[0]]
        if not local and mapped_live:                 # the whole table is empty here -> data loss, NOT a delete
            for u in mapped_live:
                maps.drop(tkey, u)
        remote = best.get(tkey, {})
        free = {}
        for uid, r in remote.items():
            if uid not in maps.by_uid[tkey] and not r.get("_deleted"):
                for k in _nat_keys(spec, r):
                    free.setdefault(k, uid)
        for lid, row in local.items():
            uid = maps.by_local[tkey].get(lid)
            sh = _to_shared(spec, row, maps)
            h = _hash(spec, sh)
            if uid is None:
                for k in _nat_keys(spec, sh):            # same record already on Drive (first time together)
                    if k in free:
                        uid = free.pop(k)
                        break
                if uid:
                    maps.put(tkey, uid, lid, h, 0)       # Drive version wins on the first join
                else:
                    maps.put(tkey, uuid.uuid4().hex, lid, h, now)
                    changed += 1
            elif h != maps.by_uid[tkey][uid][1]:
                maps.put(tkey, uid, lid, h, now)
                changed += 1
        for uid, e in list(maps.by_uid[tkey].items()):     # deleted here
            if e[0] and e[0] not in local:
                maps.put(tkey, uid, None, None, now)
                changed += 1

    # ---- 2) newer records from other computers -> this computer
    for tkey, spec in TABLES:
        remote = best.get(tkey, {})
        if not remote:
            continue
        con = _ldb(spec)
        try:
            cols = _cols(con, spec["table"])
            if not cols:
                continue
            for uid, r in remote.items():
                e = maps.by_uid[tkey].get(uid)
                rmod = r.get("_mod") or 0
                if e and rmod <= e[2]:
                    continue                                   # we have this version (or a newer one)
                if e is None and r.get("_deleted"):
                    maps.put(tkey, uid, None, None, rmod)     # deleted before we ever saw it
                    continue
                try:
                    lid = e[0] if e and e[0] else None
                    if r.get("_deleted"):
                        if lid:
                            con.execute(f"DELETE FROM [{spec['table']}] WHERE [{spec['pk']}]=?", (_pkv(spec, lid),))
                        maps.put(tkey, uid, None, None, rmod)
                    else:
                        lid = _write_local(con, spec, cols, lid, r, maps, pending)
                        new = _read_one(con, spec, cols, lid)
                        maps.put(tkey, uid, lid, _hash(spec, _to_shared(spec, new, maps)) if new else None, rmod)
                    received += 1
                except sqlite3.Error as ex:
                    errors.append(f"{LABELS.get(tkey, tkey)}: {ex}")
            con.commit()
        finally:
            con.close()

    # links that pointed to records inserted later (e.g. ticket -> parent ticket)
    renum = {}
    try:
        before = dict(maps.by_local["tickets"])
        if _renumber_tickets(best, maps):
            renum = {old: maps.local("tickets", uid) for old, uid in before.items()}
    except sqlite3.Error as ex:
        errors.append(f"ticket numbers: {ex}")
    for spec, lid, col, uid in pending:
        if spec["table"] == "tickets":
            lid = renum.get(lid, lid)
        target = maps.local(spec["fks"][col], uid)
        if target is None:
            continue
        con = _ldb(spec)
        try:
            con.execute(f"UPDATE [{spec['table']}] SET [{col}]=? WHERE [{spec['pk']}]=?",
                        (int(target) if target.isdigit() else target, _pkv(spec, lid)))
            con.commit()
        finally:
            con.close()

    # ---- 3) this computer's full record set (what goes into its own Drive file)
    rows = {}
    cut = now - 60 * 86400 * 1000
    for tkey, spec in TABLES:
        con = _ldb(spec)
        try:
            cols, local = _local_rows(con, spec)
        finally:
            con.close()
        out = {}
        for uid, (lid, h, mod) in list(maps.by_uid[tkey].items()):
            if lid and lid in local:
                sh = _to_shared(spec, local[lid], maps)
                nh = _hash(spec, sh)
                if nh != h:                                    # changed by a link fix just now
                    maps.put(tkey, uid, lid, nh, mod)
                prev = best.get(tkey, {}).get(uid) or {}
                by = prev.get("_by") if prev.get("_mod") == mod else DEVICE
                out[uid] = {**{k: v for k, v in prev.items() if k not in sh and not k.startswith("_")},
                            **sh, "_uid": uid, "_mod": mod, "_by": by or DEVICE}
            elif not lid:
                if mod and mod > cut:
                    out[uid] = {"_uid": uid, "_mod": mod, "_deleted": True, "_by": DEVICE}
                elif mod <= cut:
                    maps.drop(tkey, uid)
        if out:
            rows[tkey] = out
    maps.save()
    return rows, changed, received, errors


# =========================================================================== Google Drive
def _h():
    from tools import cloud_backup
    return {"Authorization": f"Bearer {cloud_backup._token()}"}


def _q(s):
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _list(q, fields="files(id,name,modifiedTime,size)"):
    out, page = [], None
    while True:
        params = {"q": q, "spaces": "drive", "fields": "nextPageToken," + fields, "pageSize": 1000}
        if page:
            params["pageToken"] = page
        r = requests.get(API, headers=_h(), params=params, timeout=60)
        r.raise_for_status()
        j = r.json()
        out += j.get("files", [])
        page = j.get("nextPageToken")
        if not page:
            return out


def _folder(name, parent=None, create=True):
    q = f"name='{_q(name)}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    if parent:
        q += f" and '{parent}' in parents"
    f = _list(q, "files(id,name)")
    if f:
        return f[0]["id"]
    if not create:
        return None
    body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent:
        body["parents"] = [parent]
    r = requests.post(API + "?fields=id", headers=_h(), json=body, timeout=30)
    r.raise_for_status()
    return r.json()["id"]


def _file(name, parent):
    f = _list(f"name='{_q(name)}' and '{parent}' in parents and trashed=false")
    return f[0] if f else None


def _download(fid):
    r = requests.get(f"{API}/{fid}?alt=media", headers=_h(), timeout=600)
    r.raise_for_status()
    return r.content


def _json(f):
    """Parsed JSON of a Drive file, cached by modifiedTime."""
    c = _cache.get(f["id"])
    if c and c[0] == f.get("modifiedTime"):
        return c[1]
    data = json.loads(_download(f["id"]))
    _cache[f["id"]] = (f.get("modifiedTime"), data)
    return data


def _upload(name, parent, data, mime, fid=None):
    """Create or replace a Drive file (resumable - big files OK). Returns file metadata."""
    h = _h()
    if fid:
        r = requests.patch(f"{UPLOAD}/{fid}?uploadType=resumable", headers={**h, "X-Upload-Content-Type": mime},
                           json={}, timeout=30)
    else:
        r = requests.post(f"{UPLOAD}?uploadType=resumable", headers={**h, "X-Upload-Content-Type": mime},
                          json={"name": name, "parents": [parent], "mimeType": mime}, timeout=30)
    r.raise_for_status()
    r = requests.put(r.headers["Location"], data=data, headers={"Content-Type": mime},
                     params={"fields": "id,name,modifiedTime"}, timeout=900)
    r.raise_for_status()
    return r.json()


def _move(fid, new_parent, old_parent, new_name=None):
    body = {"name": new_name} if new_name else {}
    r = requests.patch(f"{API}/{fid}", headers=_h(), json=body,
                       params={"addParents": new_parent, "removeParents": old_parent, "fields": "id"}, timeout=30)
    r.raise_for_status()


def drive_link():
    try:
        fid = _folder(FOLDER, create=False)
        return f"https://drive.google.com/drive/folders/{fid}" if fid else "https://drive.google.com"
    except Exception:
        return "https://drive.google.com"


def _remote_ws(root):
    f = _file(WS_FILE, root)
    if not f:
        return None, None
    try:
        return _json(f), f
    except Exception:
        return None, f


def _device_files(root, ws_id):
    """[(drive file meta, parsed json)] of every computer in this IT desk."""
    dev = _folder(DEVICES_FOLDER, root)
    out = []
    for f in _list(f"'{dev}' in parents and trashed=false"):
        try:
            j = _json(f)
            if j.get("workspace") == ws_id:
                out.append((f, j))
        except Exception as e:
            runtime.emit("error", f"IT desk file {f.get('name')}: {e}")
    return dev, out


# =========================================================================== workspace
def local_counts():
    _ensure_tables()
    out = {}
    for tkey, spec in TABLES:
        try:
            con = _ldb(spec)
            n = con.execute(f"SELECT COUNT(*) FROM [{spec['table']}]").fetchone()[0]
            con.close()
            if n:
                out[tkey] = n
        except Exception:
            pass
    return out


def _counts(best):
    return {k: n for k, n in ((k, sum(1 for r in v.values() if not r.get("_deleted"))) for k, v in best.items()) if n}


def describe(counts):
    main = [(k, n) for k, n in counts.items() if k in ("tickets", "assets", "software", "people", "contracts")]
    return ", ".join(f"{n} {LABELS[k].lower()}" for k, n in main) or "no records"


def check():
    """What should happen now?  dict(state=...):
    not_signed_in | ok | created (new IT desk made from this computer's data) |
    choose (IT desk found on Drive, this computer not connected) | reset (IT desk on Drive was started new elsewhere)"""
    if not signed_in():
        return {"state": "not_signed_in"}
    with _lock:
        root = _folder(FOLDER)
        ws, _ = _remote_ws(root)
        mine = meta_get("workspace")
        if not ws:
            create_workspace(root=root)
            sync_now(force=True)
            return {"state": "created", "local": local_counts()}
        _, files = _device_files(root, ws["id"])
        best = _best_of([j for _, j in files])
        last = max(files, key=lambda x: x[1].get("updated") or 0)[1] if files else {}
        info = {"remote": ws, "local": local_counts(), "remote_counts": _counts(best),
                "remote_updated": last.get("updated"), "remote_updated_by": last.get("device"),
                "computers": [j.get("device") for _, j in files]}
        if mine == ws.get("id"):
            return {"state": "ok", **info}
        return {"state": "reset" if mine else "choose", **info}


def create_workspace(root=None, name=None):
    """New IT desk on Drive (this computer's current data becomes its first data at the next sync)."""
    with _lock:
        root = root or _folder(FOLDER)
        ws = {"id": uuid.uuid4().hex, "name": name or f"METAC IT Desk {dt.date.today():%Y-%m-%d}",
              "created": _now_ms(), "created_by": DEVICE, "format": FORMAT}
        old = _file(WS_FILE, root)
        _upload(WS_FILE, root, json.dumps(ws, indent=1).encode(), "application/json", old["id"] if old else None)
        meta_set("workspace", ws["id"])
        meta_set("own_file", "")
        clear_map()
        state["need"] = ""
        return ws


def join_existing():
    """'Use old data': connect to the IT desk on Drive (this computer's own records are added, no duplicates)."""
    with _lock:
        root = _folder(FOLDER)
        ws, _ = _remote_ws(root)
        if not ws:
            raise RuntimeError("No IT desk found on Google Drive.")
        mine = meta_get("workspace")
        if mine and mine != ws["id"]:
            # this computer belonged to an older IT desk that was archived -> save its data, then start clean
            _archive_local(root, "before joining the new IT desk")
            _clear_local()
        clear_map()
        meta_set("workspace", ws["id"])
        meta_set("own_file", "")
        state["need"] = ""
    return sync_now(force=True)


def start_new(name=None):
    """'Start new': old IT desk (Drive + this computer) -> Excel in Drive > SuperAI IT Desk > Archive,
    then a new empty IT desk for work. Returns (workspace, [saved Excel names])."""
    with _lock:
        root = _folder(FOLDER)
        arch = _folder(ARCHIVE_FOLDER, root)
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H%M")
        saved = []
        ws, wsf = _remote_ws(root)
        if ws:
            dev, files = _device_files(root, ws["id"])
            best = _best_of([j for _, j in files])
            rows = {k: [r for r in v.values() if not r.get("_deleted")] for k, v in best.items()}
            title = ws.get("name") or "IT Desk"
            if any(rows.values()):
                xname = f"{title} - archive {stamp}.xlsx"
                _upload(xname, arch, export_excel(rows, title), XLSX)
                saved.append(xname)
            old = _folder(f"{title} - raw files {stamp}", arch)      # raw JSON kept too (can be re-imported)
            for f, _ in files:
                _move(f["id"], old, dev)
            if wsf:
                _move(wsf["id"], old, root)
        x = _archive_local(root, "this computer")
        if x:
            saved.append(x)
        _clear_local()
        ws = create_workspace(root=root, name=name)
    sync_now(force=True)
    return ws, saved


def _archive_local(root, why):
    """This computer's IT data -> Excel in Drive Archive + a copy of the database files in data\\.
    Returns the Excel name (None if this computer had no IT data)."""
    _ensure_tables()
    rows = {}
    for tkey, spec in TABLES:
        con = _ldb(spec)
        try:
            cols, local = _local_rows(con, spec)
        finally:
            con.close()
        if local:
            rows[tkey] = [{c: (_conv_paths(v, _p2share) if c in spec.get("paths", ()) else v) for c, v in r.items()}
                          for r in local.values()]
    keep = os.path.join(DATA_DIR, f"before_new_itdesk_{dt.datetime.now():%Y%m%d_%H%M}")
    os.makedirs(keep, exist_ok=True)
    for db in sorted({s["db"] for _, s in TABLES}):
        p = os.path.join(DATA_DIR, db)
        if os.path.exists(p):
            src, dst = sqlite3.connect(p), sqlite3.connect(os.path.join(keep, db))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
    if not rows:
        return None
    name = f"{os.environ.get('COMPUTERNAME') or platform.node()} ({why}) {dt.datetime.now():%Y-%m-%d %H%M}.xlsx"
    _upload(name, _folder(ARCHIVE_FOLDER, root), export_excel(rows, f"IT desk on {DEVICE}"), XLSX)
    return name


def _clear_local():
    _ensure_tables()
    for tkey, spec in reversed(TABLES):
        con = _ldb(spec)
        try:
            con.execute(f"DELETE FROM [{spec['table']}]")
            try:
                con.execute("DELETE FROM sqlite_sequence WHERE name=?", (spec["table"],))
            except sqlite3.Error:
                pass
            con.commit()
        finally:
            con.close()
    clear_map()


# =========================================================================== Excel
def export_excel(rows_by_table, title="IT Desk"):
    """{table key: [record dicts]} -> .xlsx bytes (Summary sheet + one sheet per table, readable dates)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Exported {dt.datetime.now():%d %b %Y %H:%M} by SuperAI on {DEVICE}"])
    ws.append([])
    ws.append(["Sheet", "Records"])
    for c in ws[4]:
        c.font = Font(bold=True)
    fill = PatternFill("solid", fgColor="0B2545")
    for tkey, _ in TABLES:
        recs = rows_by_table.get(tkey) or []
        if not recs:
            continue
        ws.append([LABELS.get(tkey, tkey), len(recs)])
        sh = wb.create_sheet(LABELS.get(tkey, tkey)[:31])
        cols = []
        for r in recs:
            for k in r:
                if k not in cols and not k.endswith("_uid") and k not in ("_deleted",):
                    cols.append(k)
        cols = [c for c in cols if not c.startswith("_")] + [c for c in cols if c.startswith("_")]
        sh.append(cols)
        for c in sh[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = fill
        for r in sorted(recs, key=lambda x: x.get("id") if isinstance(x.get("id"), (int, float)) else 0):
            line = []
            for c in cols:
                v = r.get(c)
                if c in TIME_COLS and isinstance(v, (int, float)) and v > 1e9:
                    try:
                        v = dt.datetime.fromtimestamp(v / 1000 if v > 1e12 else v)
                    except (OverflowError, OSError, ValueError):
                        pass
                elif isinstance(v, (dict, list)):
                    v = json.dumps(v, ensure_ascii=False)
                if isinstance(v, str):
                    v = v[:32000]
                line.append(v)
            sh.append(line)
        sh.freeze_panes = "A2"
        for i, c in enumerate(cols, 1):
            letter = get_column_letter(i)
            sh.column_dimensions[letter].width = min(45, max(10, len(c) + 4))
            if c in TIME_COLS:
                for cell in sh[letter][1:]:
                    cell.number_format = "dd-mm-yyyy hh:mm"
    ws.column_dimensions["A"].width = 28
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# =========================================================================== files (photos, signatures, PDFs)
def _local_files():
    out = {}
    for sub in FILE_DIRS:
        for rootdir, _, files in os.walk(os.path.join(DATA_DIR, sub)):
            for f in files:
                p = os.path.join(rootdir, f)
                out[os.path.relpath(p, DATA_DIR).replace("\\", "/")] = p
    return out


def _sync_files(root):
    fid = _folder(FILES_FOLDER, root)
    remote = {f["name"]: f for f in _list(f"'{fid}' in parents and trashed=false", "files(id,name,size)")}
    local = _local_files()
    up = down = 0
    for rel, p in local.items():
        if rel in remote:
            continue
        try:
            if os.path.getsize(p) > MAX_FILE_MB * 1e6:
                continue
            with open(p, "rb") as fh:
                _upload(rel, fid, fh.read(), "application/octet-stream")
            up += 1
        except Exception as e:
            runtime.emit("error", f"IT desk file {rel}: {e}")
    for rel, f in remote.items():
        parts = rel.split("/")
        if rel in local or ".." in parts or parts[0] not in FILE_DIRS:
            continue
        try:
            target = os.path.join(DATA_DIR, *parts)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(_download(f["id"]))
            down += 1
        except Exception as e:
            runtime.emit("error", f"IT desk file {rel}: {e}")
    return up, down


# =========================================================================== sync
def _stamp():
    """Fingerprint of the local IT databases + files (changes when anything is saved)."""
    n = 0.0
    for db in {s["db"] for _, s in TABLES}:
        for ext in ("", "-wal"):
            p = os.path.join(DATA_DIR, db + ext)
            if os.path.exists(p):
                n += os.path.getmtime(p) + os.path.getsize(p)
    for sub in FILE_DIRS:
        for _, _, files in os.walk(os.path.join(DATA_DIR, sub)):
            n += len(files)
    return f"{n:.1f}"


def sync_now(force=False):
    """Read every computer's file -> merge with this computer -> write this computer's own file. Returns status text."""
    with _lock:
        if not signed_in():
            return "not signed in to Google"
        mine = meta_get("workspace")
        if not mine:
            state["need"] = "choose"
            return "IT desk not connected yet - choose 'Use old data' or 'Start new'"
        t0 = time.time()
        root = _folder(FOLDER)
        ws, _ = _remote_ws(root)
        if not ws:
            raise RuntimeError("the IT desk folder on Google Drive is missing - press 'Check / choose data'")
        if ws.get("id") != mine:
            state["need"] = "reset"
            state["text"] = f"⚠ The IT desk on Google Drive was started new on {ws.get('created_by', '?')} - choose what to do"
            return state["text"]
        dev, files = _device_files(root, mine)
        me = f"device_{device_id()}.json"
        others = [(f, j) for f, j in files if f["name"] != me]
        own = next((f for f, _ in files if f["name"] == me), None)
        sig = "|".join(sorted(f"{f['id']}:{f.get('modifiedTime')}" for f, _ in others))
        local_changed = _stamp() != meta_get("local_stamp")
        if not force and not local_changed and own and sig == meta_get("others_sig"):
            state["text"] = f"✓ IT desk up to date {dt.datetime.now():%H:%M}"
            state["last"] = time.time()
            return state["text"]
        best = _best_of([j for _, j in files])
        rows, changed, received, errors = _merge(best)
        if changed or received or force or not own:
            body = {"format": FORMAT, "workspace": mine, "device": DEVICE, "device_id": device_id(),
                    "platform": "windows", "updated": _now_ms(), "rows": rows}
            f = _upload(me, dev, json.dumps(body, ensure_ascii=False, default=str).encode("utf-8"),
                        "application/json", own["id"] if own else None)
            _cache[f["id"]] = (f.get("modifiedTime"), body)
        up = down = 0
        if changed or received or force or time.time() - float(meta_get("files_last", "0") or 0) > 600:
            up, down = _sync_files(root)
            meta_set("files_last", time.time())
        meta_set("others_sig", sig)
        meta_set("local_stamp", _stamp())
        state["last"] = time.time()
        state["need"] = ""
        parts = []
        if received:
            parts.append(f"{received} received")
        if changed:
            parts.append(f"{changed} sent")
        if up or down:
            parts.append(f"files ↑{up} ↓{down}")
        state["text"] = (f"✓ IT desk synced {dt.datetime.now():%H:%M} - " + (", ".join(parts) or "up to date")
                         + (f" - {len(errors)} problem(s): {errors[0]}" if errors else "") + f"  [{time.time() - t0:.0f}s]")
        if received:
            runtime.emit("alert", f"☁ IT desk: {received} change(s) from your other computer(s)")
        return state["text"]


class Watcher(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="itdesk-sync")
        self.stop = threading.Event()

    def run(self):
        self.stop.wait(30)
        while not self.stop.is_set():
            if config.get("itdesk_sync", True) and signed_in() and meta_get("workspace") and not state["need"]:
                try:
                    sync_now()
                except Exception as e:
                    state["text"] = f"⚠ IT desk sync: {e}"
                    runtime.emit("error", f"IT desk sync: {e}")
            self.stop.wait(max(30, int(config.get("itdesk_sync_seconds", 60) or 60)))


def start():
    global watcher
    if watcher is None or not watcher.is_alive():
        watcher = Watcher()
        watcher.start()
    return watcher


def on_close():
    """SuperAI closing: one last sync (max ~20 s)."""
    if config.get("itdesk_sync", True) and signed_in() and meta_get("workspace") and not state["need"]:
        t = threading.Thread(target=sync_now, daemon=True)
        t.start()
        t.join(20)
