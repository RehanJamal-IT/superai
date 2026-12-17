"""
Stops "database is locked" everywhere in SuperAI.
Every sqlite3.connect() in the whole program (main window, 24/7 agents, worker windows) now
  - waits up to 30 seconds for another writer instead of failing at once
  - uses WAL mode (readers never block the writer)
Import once, as early as possible:   import core.dbfix
"""
import sqlite3

_orig = sqlite3.connect


import time


class _Con(sqlite3.Connection):
    """A connection that waits and retries a few times when SQLite says 'locked' / 'busy'."""

    def _retry(self, fn, *a):
        for i in range(5):
            try:
                return fn(*a)
            except sqlite3.OperationalError as e:
                m = str(e).lower()
                if ("locked" not in m and "busy" not in m) or i == 4:
                    raise
                time.sleep(1 + i)

    def execute(self, *a, **k):
        return self._retry(super().execute, *a, **k)

    def executemany(self, *a, **k):
        return self._retry(super().executemany, *a, **k)

    def commit(self):
        return self._retry(super().commit)


def _connect(database, *a, **kw):
    if len(a) == 0 and "timeout" not in kw:
        kw["timeout"] = 30
    if "factory" not in kw and len(a) < 5:
        kw["factory"] = _Con
    con = _orig(database, *a, **kw)
    try:
        d = str(database)
        if d and d != ":memory:" and "mode=ro" not in d:
            con.execute("PRAGMA busy_timeout=30000")
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass
    return con


if sqlite3.connect is _orig:
    sqlite3.connect = _connect
