"""Chat + task history (data/history.db).

sessions : one row per conversation (desktop window or phone/Telegram), never lost when you press "New chat"
messages : every user question and AI answer of a session
tasks    : every job the agent did - request, answer, which tools it used (with short results), time taken, status
"""
import json
import os
import sqlite3
import threading
import time

from core.config import ROOT

DB_PATH = os.path.join(ROOT, "data", "history.db")
_lock = threading.RLock()
_con = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, source TEXT, started REAL, updated REAL,
  pinned INTEGER DEFAULT 0, groups TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, role TEXT, text TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS ix_msg_session ON messages(session_id);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, ts REAL, request TEXT, answer TEXT,
  tools TEXT, steps INTEGER, seconds REAL, status TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS ix_task_session ON tasks(session_id);
CREATE TABLE IF NOT EXISTS phone_map(phone_id TEXT PRIMARY KEY, session_id INTEGER, updated REAL);
"""


def db():
    global _con
    with _lock:
        if _con is None:
            os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
            _con = sqlite3.connect(DB_PATH, check_same_thread=False)
            _con.row_factory = sqlite3.Row
            _con.executescript(SCHEMA)
            _con.commit()
        return _con


def _title(text):
    t = " ".join((text or "").split())
    if t.startswith("(Message from Rehan's PHONE"):
        t = t.split(")", 1)[-1].strip()
    return (t[:70] + "…") if len(t) > 70 else (t or "New chat")


# ---------------------------------------------------------------- sessions
def new_session(first_text, source="desktop"):
    now = time.time()
    with _lock:
        c = db().execute("INSERT INTO sessions(title, source, started, updated) VALUES(?,?,?,?)",
                         (_title(first_text), source, now, now))
        db().commit()
        return c.lastrowid


def add_message(session_id, role, text):
    if not session_id:
        return
    now = time.time()
    with _lock:
        db().execute("INSERT INTO messages(session_id, role, text, ts) VALUES(?,?,?,?)", (session_id, role, text, now))
        db().execute("UPDATE sessions SET updated=? WHERE id=?", (now, session_id))
        db().commit()


def set_groups(session_id, groups):
    with _lock:
        db().execute("UPDATE sessions SET groups=? WHERE id=?", (",".join(sorted(groups or [])), session_id))
        db().commit()


def rename(session_id, title):
    with _lock:
        db().execute("UPDATE sessions SET title=? WHERE id=?", (title.strip()[:120] or "Chat", session_id))
        db().commit()


def pin(session_id, on=True):
    with _lock:
        db().execute("UPDATE sessions SET pinned=? WHERE id=?", (1 if on else 0, session_id))
        db().commit()


def delete_session(session_id):
    with _lock:
        db().execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        db().execute("DELETE FROM tasks WHERE session_id=?", (session_id,))
        db().execute("DELETE FROM sessions WHERE id=?", (session_id,))
        db().execute("UPDATE phone_map SET session_id=-1 WHERE session_id=?", (session_id,))  # don't re-import it
        db().commit()


def get_session(session_id):
    r = db().execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
    return dict(r) if r else None


def messages(session_id):
    return [dict(r) for r in db().execute(
        "SELECT role, text, ts FROM messages WHERE session_id=? ORDER BY id", (session_id,))]


def list_sessions(search="", source="", limit=300):
    q = ("SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id=s.id) AS n FROM sessions s WHERE 1=1")
    args = []
    if source:
        q += " AND s.source=?"; args.append(source)
    if search:
        like = f"%{search}%"
        q += " AND (s.title LIKE ? OR s.id IN (SELECT session_id FROM messages WHERE text LIKE ?))"
        args += [like, like]
    q += " ORDER BY s.pinned DESC, s.updated DESC LIMIT ?"
    args.append(limit)
    return [dict(r) for r in db().execute(q, args)]


def last_session(source="desktop"):
    r = db().execute("SELECT id FROM sessions WHERE source=? ORDER BY updated DESC LIMIT 1", (source,)).fetchone()
    return r["id"] if r else None


def export_markdown(session_id, path):
    s = get_session(session_id)
    if not s:
        return None
    out = [f"# {s['title']}", f"_{s['source']} chat - {time.strftime('%Y-%m-%d %H:%M', time.localtime(s['started']))}_", ""]
    for m in messages(session_id):
        who = "**You**" if m["role"] == "user" else "**SuperAI**"
        out += [f"{who} ({time.strftime('%H:%M', time.localtime(m['ts']))}):", "", m["text"], ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return path


# ---------------------------------------------------------------- tasks
def trace_tools(trace):
    """Turns the agent's message trace into a short list of tool calls + results."""
    calls, results = [], {}
    for m in trace or []:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            for c in m["tool_calls"]:
                calls.append({"id": c.get("id"), "name": c.get("name"),
                              "args": json.dumps(c.get("arguments"), ensure_ascii=False, default=str)[:400]})
        elif m.get("role") == "tool":
            results[m.get("tool_call_id")] = (m.get("content") or "")[:1200]
    for c in calls:
        c["result"] = results.get(c.pop("id"), "")
    return calls


def add_task(session_id, request, answer, trace, seconds, status="done", source="desktop"):
    tools = trace_tools(trace)
    steps = sum(1 for m in (trace or []) if m.get("role") == "assistant") + 1
    with _lock:
        c = db().execute("INSERT INTO tasks(session_id, ts, request, answer, tools, steps, seconds, status, source) "
                         "VALUES(?,?,?,?,?,?,?,?,?)",
                         (session_id, time.time(), request, answer, json.dumps(tools, ensure_ascii=False), steps,
                          round(seconds, 1), status, source))
        db().commit()
        return c.lastrowid


def list_tasks(search="", only_tools=False, limit=500):
    q = "SELECT * FROM tasks WHERE 1=1"
    args = []
    if search:
        like = f"%{search}%"
        q += " AND (request LIKE ? OR answer LIKE ? OR tools LIKE ?)"; args += [like, like, like]
    if only_tools:
        q += " AND tools != '[]'"
    q += " ORDER BY id DESC LIMIT ?"; args.append(limit)
    out = []
    for r in db().execute(q, args):
        d = dict(r)
        try:
            d["tools"] = json.loads(d["tools"] or "[]")
        except Exception:
            d["tools"] = []
        out.append(d)
    return out


def get_task(task_id):
    r = db().execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["tools"] = json.loads(d["tools"] or "[]")
    return d


def delete_task(task_id):
    with _lock:
        db().execute("DELETE FROM tasks WHERE id=?", (task_id,))
        db().commit()


def stats():
    c = db()
    return {"chats": c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
            "messages": c.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
            "tasks": c.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]}


def import_android(index, files):
    """Phone app History (from the Google Drive backup) -> sessions with source 'android'. Re-sync updates them."""
    n = 0
    with _lock:
        c = db()
        for s in index or []:
            pid = str(s.get("id"))
            raw = files.get(f"sessions/{pid}.json")
            if not raw:
                continue
            up = (s.get("up") or 0) / 1000.0
            row = c.execute("SELECT session_id, updated FROM phone_map WHERE phone_id=?", (pid,)).fetchone()
            if row and row["session_id"] == -1:
                continue                                  # you deleted it on the laptop
            if row and get_session(row["session_id"]) and row["updated"] >= up:
                n += 1
                continue
            msgs = json.loads(raw or "[]")
            title = s.get("ti") or "Phone chat"
            if row and get_session(row["session_id"]):
                sid = row["session_id"]
                c.execute("DELETE FROM messages WHERE session_id=?", (sid,))
                c.execute("UPDATE sessions SET title=?, updated=? WHERE id=?", (title, up, sid))
            else:
                sid = c.execute("INSERT INTO sessions(title, source, started, updated) VALUES(?,?,?,?)",
                                (title, "android", (s.get("c") or 0) / 1000.0, up)).lastrowid
            for m in msgs:
                c.execute("INSERT INTO messages(session_id, role, text, ts) VALUES(?,?,?,?)",
                          (sid, "user" if m.get("u") else "ai", m.get("t", ""), (m.get("ts") or 0) / 1000.0))
            c.execute("INSERT OR REPLACE INTO phone_map(phone_id, session_id, updated) VALUES(?,?,?)", (pid, sid, up))
            n += 1
        c.commit()
    return n


def import_old_conversations():
    """One time: old chats from memory.db (before history existed) become one 'Older chats' session per day."""
    from core.config import config
    if config.get("history_imported"):
        return 0
    n = 0
    try:
        from memory.db import memory
        rows = memory.con.execute("SELECT ts, user, answer, trace FROM conversations ORDER BY ts").fetchall()
        by_day = {}
        for ts, user, answer, trace in rows:
            try:
                t = float(ts)
            except Exception:
                continue
            by_day.setdefault(time.strftime("%Y-%m-%d", time.localtime(t)), []).append((t, user, answer, trace))
        with _lock:
            for day, items in by_day.items():
                c = db().execute("INSERT INTO sessions(title, source, started, updated) VALUES(?,?,?,?)",
                                 (f"Older chats {day} - {_title(items[0][1])[:50]}", "old", items[0][0], items[-1][0]))
                sid = c.lastrowid
                for t, user, answer, trace in items:
                    db().execute("INSERT INTO messages(session_id, role, text, ts) VALUES(?,?,?,?)",
                                 (sid, "user", user, t))
                    db().execute("INSERT INTO messages(session_id, role, text, ts) VALUES(?,?,?,?)",
                                 (sid, "ai", answer, t))
                    try:
                        tools = trace_tools(json.loads(trace or "[]"))
                    except Exception:
                        tools = []
                    db().execute("INSERT INTO tasks(session_id, ts, request, answer, tools, steps, seconds, status, "
                                 "source) VALUES(?,?,?,?,?,?,?,?,?)",
                                 (sid, t, user, answer, json.dumps(tools, ensure_ascii=False), len(tools) + 1, 0,
                                  "done", "old"))
                    n += 1
            db().commit()
    except Exception:
        pass
    config.set("history_imported", True)
    return n
