"""
NEW JOINER / LEAVER CHECKLISTS - nothing is forgotten.

A joiner checklist: AD / M365 account, licence, MFA, laptop handover (inventory), Intune, e-mail signature, groups,
shared folders, printer, software... A leaver checklist: disable account, convert mailbox, reclaim licence, and one
line for EVERY item the person has in the inventory (laptop, phone, software) so you collect everything back.
You edit the template lists in IT desk > Joiners / Leavers.
"""
import json
import os
import sqlite3
import threading
import time

from core.config import config, DATA_DIR
from tools.registry import tool

DB = os.path.join(DATA_DIR, "checklists.db")
_lock = threading.Lock()

JOINER = ["Create AD / Entra account (name.surname, correct OU / department)",
          "Assign Microsoft 365 licence", "Add to department groups / distribution lists / Teams",
          "Shared folders and mapped drives access", "Set up MFA (Authenticator) with the user",
          "Prepare laptop / PC: Windows updates, Intune enrolled, BitLocker on",
          "Install software (AutoCAD / Adobe / Primavera ... as needed)",
          "Hand over laptop + accessories (Inventory > Handover form signed)",
          "Mobile phone / SIM (if needed)", "E-mail signature", "Printer added + test print",
          "VPN / FortiClient (site / home users)", "Give the 'IT Help' app + show how to report problems",
          "Short IT rules: passwords, phishing, data"]
LEAVER = ["Get last working day from HR", "Disable account on the last day (AD + Entra), sign out all sessions",
          "Change / remove MFA methods", "Mailbox: convert to shared mailbox or forward to the manager",
          "OneDrive: give the manager access / move the files", "Remove from groups, Teams, shared folders",
          "Reclaim Microsoft 365 licence", "Remove from VPN / remote access",
          "Wipe / retire the device in Intune (after the files are saved)", "Collect ID / access card (with HR)"]


def _db():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS lists(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, person TEXT, "
                "email TEXT, dept TEXT, day TEXT, created REAL, items TEXT, done INTEGER DEFAULT 0, notes TEXT DEFAULT '')")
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


def template(kind):
    return list(config.get(f"checklist_{kind}") or (JOINER if kind == "joiner" else LEAVER))


def set_template(kind, items):
    config.set(f"checklist_{kind}", [i.strip() for i in items if i.strip()])


def create(kind, person, email="", dept="", day=""):
    items = [{"text": t, "done": False, "time": None} for t in template(kind)]
    if kind == "leaver":
        try:
            from tools import inventory
            assets, sw = inventory.user_items(email or person)
            if not assets and email:
                assets, sw = inventory.user_items(person)
            for a in assets:
                items.insert(1, {"text": f"Collect {a['type']} {a['tag']} ({a['brand'] or ''} {a['model'] or ''}, "
                                         f"SN {a['serial'] or '-'}) -> Inventory > Return", "done": False, "time": None,
                                 "asset": a["id"]})
            for s in sw:
                items.insert(1, {"text": f"Remove / reclaim software licence: {s['name']}", "done": False, "time": None})
        except Exception:
            pass
    return _q("INSERT INTO lists(kind,person,email,dept,day,created,items) VALUES(?,?,?,?,?,?,?)",
              (kind, person.strip(), email.strip(), dept.strip(), day.strip(), time.time(), json.dumps(items)),
              commit=True)


def get(lid):
    r = _q("SELECT * FROM lists WHERE id=?", (int(lid),))
    if not r:
        return None
    r[0]["items"] = json.loads(r[0]["items"] or "[]")
    return r[0]


def all_lists(open_only=False):
    rows = _q("SELECT * FROM lists " + ("WHERE done=0 " if open_only else "") + "ORDER BY done, created DESC")
    for r in rows:
        r["items"] = json.loads(r["items"] or "[]")
    return rows


def tick(lid, idx, done=True):
    c = get(lid)
    if not c or not (0 <= idx < len(c["items"])):
        return
    c["items"][idx]["done"] = bool(done)
    c["items"][idx]["time"] = time.time() if done else None
    all_done = all(i["done"] for i in c["items"])
    _q("UPDATE lists SET items=?, done=? WHERE id=?", (json.dumps(c["items"]), 1 if all_done else 0, int(lid)),
       commit=True)


def delete(lid):
    _q("DELETE FROM lists WHERE id=?", (int(lid),), commit=True)


@tool("Start a NEW JOINER or LEAVER checklist for a person (leaver list includes every laptop / phone / software "
      "the person has in the inventory).",
      {"kind": ("string", "joiner or leaver"), "person": ("string", "full name"), "email": ("string", ""),
       "dept": ("string", ""), "day": ("string", "first / last working day")}, required=["kind", "person"])
def checklist_start(kind, person, email="", dept="", day=""):
    kind = "leaver" if kind.lower().startswith("l") else "joiner"
    lid = create(kind, person, email, dept, day)
    c = get(lid)
    return f"{kind.title()} checklist #{lid} for {person}:\n" + "\n".join(f"[ ] {i['text']}" for i in c["items"])


@tool("Show open joiner / leaver checklists and what is still missing.")
def checklist_open():
    rows = all_lists(True)
    if not rows:
        return "No open joiner / leaver checklists."
    return "\n".join(f"#{r['id']} {r['kind']} {r['person']} ({r['day'] or '-'}): "
                     f"{sum(i['done'] for i in r['items'])}/{len(r['items'])} done; missing: "
                     + "; ".join(i["text"][:50] for i in r["items"] if not i["done"])[:400] for r in rows)
