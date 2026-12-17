"""
NETWORK MONITOR - SuperAI checks your important devices every few minutes and tells you when something goes DOWN
(before users call): firewall, servers, switches, printers, NAS, site internet, websites.

Checks (no extra software): ping, TCP port (e.g. 443, 3389, 445) or web page (http/https).
A device is DOWN after 2 failed checks in a row (no false alarms from one lost ping); you get an alert in SuperAI +
Telegram, and again when it is UP (with how long it was down). Uptime % per device for the monthly report.
"""
import datetime as dt
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time

import requests

from core.config import config, DATA_DIR
from core.runtime import runtime
from tools.registry import tool

DB = os.path.join(DATA_DIR, "monitor.db")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_lock = threading.Lock()
watcher = None


def _db():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS targets(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, host TEXT, kind TEXT DEFAULT 'ping',
      port INTEGER DEFAULT 0, site TEXT DEFAULT '', important INTEGER DEFAULT 1, enabled INTEGER DEFAULT 1,
      state TEXT DEFAULT '?', since REAL, fails INTEGER DEFAULT 0, last_ms REAL, last_check REAL);
    CREATE TABLE IF NOT EXISTS checks(target_id INTEGER, time REAL, ok INTEGER, ms REAL);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, target_id INTEGER, time REAL, state TEXT,
      minutes REAL DEFAULT 0);
    """)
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


def targets():
    return _q("SELECT * FROM targets ORDER BY site, name")


def add_target(name, host, kind="ping", port=0, site="", important=True):
    return _q("INSERT INTO targets(name,host,kind,port,site,important,since) VALUES(?,?,?,?,?,?,?)",
              (name.strip(), host.strip(), kind, int(port or 0), site.strip(), 1 if important else 0, time.time()),
              commit=True)


def delete_target(tid):
    for t in ("checks", "events"):
        _q(f"DELETE FROM {t} WHERE target_id=?", (int(tid),), commit=True)
    _q("DELETE FROM targets WHERE id=?", (int(tid),), commit=True)


def set_enabled(tid, on):
    _q("UPDATE targets SET enabled=? WHERE id=?", (1 if on else 0, int(tid)), commit=True)


# ------------------------------------------------------------------ one check
def check(t):
    """Returns (ok, ms)."""
    t0 = time.time()
    host = t["host"]
    try:
        if t["kind"] == "http":
            url = host if host.startswith("http") else f"https://{host}"
            r = requests.get(url, timeout=10, allow_redirects=True)
            return r.status_code < 500, (time.time() - t0) * 1000
        if t["kind"] == "tcp":
            with socket.create_connection((host, int(t["port"] or 443)), timeout=4):
                return True, (time.time() - t0) * 1000
        # ping (fixed command, only the host you entered)
        if sys.platform == "win32":
            cmd = ["ping", "-n", "1", "-w", "1500", host]
        else:
            cmd = ["ping", "-c", "1", "-W", "2", host]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW)
        ok = p.returncode == 0 and ("TTL=" in p.stdout.upper() or sys.platform != "win32")
        return ok, (time.time() - t0) * 1000
    except Exception:
        return False, None


def run_once():
    changes = []
    for t in targets():
        if not t["enabled"]:
            continue
        ok, ms = check(t)
        now = time.time()
        _q("INSERT INTO checks(target_id,time,ok,ms) VALUES(?,?,?,?)", (t["id"], now, 1 if ok else 0, ms), commit=True)
        fails = 0 if ok else t["fails"] + 1
        state = t["state"]
        new_state = "UP" if ok else ("DOWN" if fails >= 2 else state)
        if new_state != state and new_state in ("UP", "DOWN"):
            minutes = (now - (t["since"] or now)) / 60
            _q("INSERT INTO events(target_id,time,state,minutes) VALUES(?,?,?,?)",
               (t["id"], now, new_state, minutes if new_state == "UP" else 0), commit=True)
            _q("UPDATE targets SET since=? WHERE id=?", (now, t["id"]), commit=True)
            if state != "?":
                changes.append((t, new_state, minutes))
        _q("UPDATE targets SET state=?, fails=?, last_ms=?, last_check=? WHERE id=?",
           (new_state, fails, ms, now, t["id"]), commit=True)
    _q("DELETE FROM checks WHERE time<?", (time.time() - 40 * 86400,), commit=True)
    for t, st, minutes in changes:
        where = f" ({t['site']})" if t["site"] else ""
        msg = (f"🔴 DOWN: {t['name']}{where} - {t['host']}" if st == "DOWN" else
               f"🟢 UP again: {t['name']}{where} - was down {minutes:.0f} min")
        runtime.emit("alert", msg)
        if t["important"]:
            try:
                from tools import notify
                notify.send(msg)
            except Exception:
                pass
    return changes


def uptime(tid, days=30):
    r = _q("SELECT COUNT(*) AS n, SUM(ok) AS ok FROM checks WHERE target_id=? AND time>?",
           (int(tid), time.time() - days * 86400))[0]
    return (r["ok"] or 0) / r["n"] * 100 if r["n"] else None


def events(limit=200):
    return _q("SELECT e.*, t.name, t.site FROM events e JOIN targets t ON t.id=e.target_id ORDER BY e.time DESC LIMIT ?",
              (limit,))


class Watcher(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="net-monitor")
        self.stop = threading.Event()

    def run(self):
        self.stop.wait(30)
        while not self.stop.is_set():
            if config.get("monitor_on", True) and targets():
                try:
                    run_once()
                except Exception as e:
                    runtime.emit("error", f"monitor: {e}")
            self.stop.wait(max(60, int(config.get("monitor_minutes", 5)) * 60))


def start():
    global watcher
    if watcher is None or not watcher.is_alive():
        watcher = Watcher()
        watcher.start()
    return watcher


@tool("NETWORK MONITOR status: which devices / sites / servers are UP or DOWN now, uptime % (30 days), "
      "last outages.")
def network_status():
    ts = targets()
    if not ts:
        return "No devices are monitored yet (IT desk > Monitor > Add)."
    out = []
    for t in ts:
        u = uptime(t["id"])
        out.append(f"{'🟢' if t['state'] == 'UP' else '🔴' if t['state'] == 'DOWN' else '⚪'} {t['name']} "
                   f"({t['site'] or '-'}, {t['host']}) {t['state']}" + (f", {t['last_ms']:.0f} ms" if t["last_ms"] else "")
                   + (f", uptime {u:.1f}%" if u is not None else ""))
    ev = events(10)
    if ev:
        out.append("Recent:")
        out += [f"- {dt.datetime.fromtimestamp(e['time']):%d %b %H:%M} {e['name']} {e['state']}"
                + (f" (down {e['minutes']:.0f} min)" if e["state"] == "UP" and e["minutes"] else "") for e in ev]
    return "\n".join(out)
