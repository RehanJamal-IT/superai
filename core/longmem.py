"""
LONG MEMORY ON THE SSD - the AI can look back through EVERYTHING you ever talked about, not only the last few messages.

A language model can only hold ~32,000 tokens at once (its "context"). Making that 1,000,000 is not possible on a 16 GB card
(the memory cost grows with every token). So SuperAI does what people do: it WRITES everything on your SSD and, for each new
question, READS BACK only the few old pieces that match, and puts them in front of the AI. That way the usable memory is as big
as your disk, while the AI itself stays small and fast.

  data\\longmem.db   a copy of every chat message (from data\\history.db) with a fast full-text index (SQLite FTS5)
Honest notes: search is by KEYWORDS (not meaning), so the AI finds old chats when the same words appear again. Old chats of the
Android app / imports are included only if they were saved in History. Nothing is sent online.
"""
import os
import re
import sqlite3
import threading
import time

from core.config import DATA_DIR

DB_PATH = os.path.join(DATA_DIR, "longmem.db")
HIST_PATH = os.path.join(DATA_DIR, "history.db")
TARGET_TOKENS = 1_000_000            # the size you asked for; the real limit is only your disk
_lock = threading.Lock()
_con = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, src_id INTEGER UNIQUE, session_id INTEGER, role TEXT, text TEXT, ts REAL);
CREATE VIRTUAL TABLE IF NOT EXISTS turns_fts USING fts5(text, content='turns', content_rowid='id', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS turns_ai AFTER INSERT ON turns BEGIN
  INSERT INTO turns_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def _db():
    global _con
    with _lock:
        if _con is None:
            os.makedirs(DATA_DIR, exist_ok=True)
            _con = sqlite3.connect(DB_PATH, check_same_thread=False)
            _con.row_factory = sqlite3.Row
            _con.executescript(SCHEMA)
            _con.commit()
        return _con


def est_tokens(text):
    """Rough: about 1 token per 3.5 characters (English ~4, Urdu script a bit less). An estimate, not exact."""
    return int(len(text or "") / 3.5) + 1


def sync():
    """Copy new chat messages from History into the long memory (cheap; safe to call often)."""
    if not os.path.exists(HIST_PATH):
        return 0
    con = _db()
    with _lock:
        row = con.execute("SELECT v FROM meta WHERE k='last_src'").fetchone()
        last = int(row["v"]) if row else 0
        h = sqlite3.connect(HIST_PATH, timeout=30)
        try:
            rows = h.execute("SELECT id, session_id, role, text, ts FROM messages WHERE id>? ORDER BY id LIMIT 5000", (last,)).fetchall()
        finally:
            h.close()
        for r in rows:
            if r[3] and len(r[3].strip()) > 3:
                con.execute("INSERT OR IGNORE INTO turns(src_id, session_id, role, text, ts) VALUES(?,?,?,?,?)", r)
        if rows:
            con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('last_src', ?)", (str(rows[-1][0]),))
        con.commit()
        return len(rows)


def _q(text):
    words = []
    for w in re.findall(r"\w{3,}", (text or "").lower()):
        if w not in words:
            words.append(w)
    return " OR ".join(f'"{w}"' for w in words[:16]) or None


def recall(query, budget_tokens=2500, skip_texts=()):
    """The best matching OLD messages, trimmed to a token budget. Returns a string for the system prompt ('' if nothing)."""
    try:
        sync()
        q = _q(query)
        if not q:
            return ""
        con = _db()
        rows = con.execute(
            "SELECT t.session_id, t.role, t.text, t.ts, bm25(turns_fts) AS s FROM turns_fts JOIN turns t ON t.id=turns_fts.rowid "
            "WHERE turns_fts MATCH ? ORDER BY s LIMIT 12", (q,)).fetchall()
    except Exception:
        return ""
    skip = {(s or "")[:200] for s in skip_texts}
    out, used = [], 0
    for r in rows:
        txt = " ".join((r["text"] or "").split())
        if txt[:200] in skip or len(txt) < 12:
            continue
        txt = txt[:600] + ("..." if len(txt) > 600 else "")
        cost = est_tokens(txt) + 12
        if used + cost > budget_tokens:
            break
        who = "Rehan" if r["role"] == "user" else "You (AI)"
        out.append(f"- {time.strftime('%d %b %Y', time.localtime(r['ts']))} {who}: {txt}")
        used += cost
    if not out:
        return ""
    return ("\nFrom your LONG MEMORY (older chats saved on disk; they may be outdated - use only if they help):\n" + "\n".join(out))


def stats():
    try:
        sync()
        con = _db()
        n, chars = con.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(text)),0) FROM turns").fetchone()
        tok = int(chars / 3.5)
        size = os.path.getsize(DB_PATH) / 1e6 if os.path.exists(DB_PATH) else 0
        return {"messages": n, "tokens": tok, "target": TARGET_TOKENS, "db_mb": round(size, 2)}
    except Exception as e:
        return {"error": str(e)}


def bar(tok, target=TARGET_TOKENS, width=20):
    k = min(1.0, tok / target)
    return "█" * int(k * width) + "░" * (width - int(k * width)) + f" {k * 100:.2f}%"
