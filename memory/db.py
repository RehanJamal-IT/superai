"""
SuperAI long-term memory - one SQLite file on your D: drive (SuperAI\\data\\memory.db).
  knowledge      : facts / research the AI learned (full-text + semantic search)
  doc_chunks     : your indexed files (search inside GBs of documents instantly)
  conversations  : every chat, for later recall
"""
import json
import os
import re
import sqlite3
import struct
import threading
import time

from core.config import DATA_DIR

DB_PATH = os.path.join(DATA_DIR, "memory.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge(
  id INTEGER PRIMARY KEY, topic TEXT, content TEXT, source TEXT, created REAL);
CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(topic, content, content='knowledge', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS k_ai AFTER INSERT ON knowledge BEGIN
  INSERT INTO knowledge_fts(rowid, topic, content) VALUES (new.id, new.topic, new.content); END;
CREATE TRIGGER IF NOT EXISTS k_ad AFTER DELETE ON knowledge BEGIN
  INSERT INTO knowledge_fts(knowledge_fts, rowid, topic, content) VALUES('delete', old.id, old.topic, old.content); END;

CREATE TABLE IF NOT EXISTS doc_chunks(
  id INTEGER PRIMARY KEY, path TEXT, chunk_no INTEGER, text TEXT);
CREATE INDEX IF NOT EXISTS idx_chunks_path ON doc_chunks(path);
CREATE VIRTUAL TABLE IF NOT EXISTS doc_fts USING fts5(text, content='doc_chunks', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS d_ai AFTER INSERT ON doc_chunks BEGIN
  INSERT INTO doc_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS d_ad AFTER DELETE ON doc_chunks BEGIN
  INSERT INTO doc_fts(doc_fts, rowid, text) VALUES('delete', old.id, old.text); END;
CREATE TABLE IF NOT EXISTS indexed_files(path TEXT PRIMARY KEY, mtime REAL, size INTEGER, chunks INTEGER);

CREATE TABLE IF NOT EXISTS embeddings(kind TEXT, ref_id INTEGER, vec BLOB, PRIMARY KEY(kind, ref_id));

CREATE TABLE IF NOT EXISTS conversations(
  id INTEGER PRIMARY KEY, ts REAL, user TEXT, answer TEXT, trace TEXT);
"""


def _fts_query(text):
    words = [w for w in re.findall(r"\w{2,}", text.lower())][:20]
    return " OR ".join(f'"{w}"' for w in words) if words else None


def _pack(vec):
    return struct.pack(f"{len(vec)}f", *vec)


def _unpack(blob):
    return struct.unpack(f"{len(blob) // 4}f", blob)


class Memory:
    def __init__(self, path=DB_PATH):
        self.lock = threading.RLock()
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=NORMAL")
        self.con.executescript(SCHEMA)
        self.con.commit()

    # ------------------------------------------------ embeddings (GPU via Ollama, optional)
    def _embed(self, texts):
        try:
            from core.llm import local_brain
            return local_brain().embed(texts)
        except Exception:
            return None

    def _store_vec(self, kind, ref_id, vec):
        self.con.execute("INSERT OR REPLACE INTO embeddings VALUES(?,?,?)", (kind, ref_id, _pack(vec)))

    def _vector_search(self, kind, query, limit):
        q = self._embed([query])
        if not q:
            return []
        import numpy as np
        qv = np.array(q[0], dtype=np.float32)
        qv /= (np.linalg.norm(qv) + 1e-9)
        rows = self.con.execute("SELECT ref_id, vec FROM embeddings WHERE kind=?", (kind,)).fetchall()
        if not rows:
            return []
        ids = [r[0] for r in rows]
        mat = np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(len(rows), -1)
        mat = mat / (np.linalg.norm(mat, axis=1, keepdims=True) + 1e-9)
        sims = mat @ qv
        top = np.argsort(-sims)[:limit]
        return [(ids[i], float(sims[i])) for i in top if sims[i] > 0.35]

    # ------------------------------------------------ knowledge
    def add_knowledge(self, topic, content, source="user", embed=True):
        with self.lock:
            cur = self.con.execute("INSERT INTO knowledge(topic, content, source, created) VALUES(?,?,?,?)",
                                   (topic, content, source, time.time()))
            kid = cur.lastrowid
            if embed:
                v = self._embed([f"{topic}: {content}"[:8000]])
                if v:
                    self._store_vec("k", kid, v[0])
            self.con.commit()
            return kid

    def search_knowledge(self, query, limit=6):
        with self.lock:
            results = {}
            q = _fts_query(query)
            if q:
                for r in self.con.execute(
                        "SELECT k.id, k.topic, k.content, k.source, k.created, bm25(knowledge_fts) AS s "
                        "FROM knowledge_fts JOIN knowledge k ON k.id = knowledge_fts.rowid "
                        "WHERE knowledge_fts MATCH ? ORDER BY s LIMIT ?", (q, limit)):
                    results[r["id"]] = dict(r)
            for kid, sim in self._vector_search("k", query, limit):
                if kid not in results:
                    r = self.con.execute("SELECT id, topic, content, source, created FROM knowledge WHERE id=?",
                                         (kid,)).fetchone()
                    if r:
                        results[kid] = dict(r)
            return list(results.values())[:limit]

    def delete_knowledge(self, kid):
        with self.lock:
            self.con.execute("DELETE FROM knowledge WHERE id=?", (kid,))
            self.con.execute("DELETE FROM embeddings WHERE kind='k' AND ref_id=?", (kid,))
            self.con.commit()

    def list_knowledge(self, limit=500):
        return [dict(r) for r in self.con.execute(
            "SELECT id, topic, substr(content,1,300) AS content, source, created FROM knowledge "
            "ORDER BY id DESC LIMIT ?", (limit,))]

    # ------------------------------------------------ documents
    def index_file(self, path, text_iter, mtime, size, embed=False):
        """text_iter yields text chunks (~2000 chars)."""
        with self.lock:
            old = self.con.execute("SELECT mtime FROM indexed_files WHERE path=?", (path,)).fetchone()
            if old and abs(old[0] - mtime) < 1:
                return 0
            ids = [r[0] for r in self.con.execute("SELECT id FROM doc_chunks WHERE path=?", (path,))]
            self.con.execute("DELETE FROM doc_chunks WHERE path=?", (path,))
            if ids:
                self.con.executemany("DELETE FROM embeddings WHERE kind='d' AND ref_id=?", [(i,) for i in ids])
        n, batch = 0, []
        for chunk in text_iter:
            if not chunk.strip():
                continue
            with self.lock:
                cid = self.con.execute("INSERT INTO doc_chunks(path, chunk_no, text) VALUES(?,?,?)",
                                       (path, n, chunk)).lastrowid
            batch.append((cid, chunk))
            n += 1
            if embed and len(batch) >= 64:
                self._embed_batch(batch)
                batch = []
            if n % 500 == 0:
                with self.lock:
                    self.con.commit()
        if embed and batch:
            self._embed_batch(batch)
        with self.lock:
            self.con.execute("INSERT OR REPLACE INTO indexed_files VALUES(?,?,?,?)", (path, mtime, size, n))
            self.con.commit()
        return n

    def _embed_batch(self, batch):
        vecs = self._embed([t[:4000] for _, t in batch])
        if vecs:
            with self.lock:
                for (cid, _), v in zip(batch, vecs):
                    self._store_vec("d", cid, v)

    def search_docs(self, query, limit=10):
        with self.lock:
            out, seen = [], set()
            q = _fts_query(query)
            if q:
                for r in self.con.execute(
                        "SELECT c.id, c.path, c.chunk_no, snippet(doc_fts, 0, '[', ']', ' ... ', 40) AS snip, "
                        "bm25(doc_fts) AS s FROM doc_fts JOIN doc_chunks c ON c.id = doc_fts.rowid "
                        "WHERE doc_fts MATCH ? ORDER BY s LIMIT ?", (q, limit)):
                    out.append(dict(r))
                    seen.add(r["id"])
            for cid, sim in self._vector_search("d", query, limit):
                if cid in seen:
                    continue
                r = self.con.execute("SELECT id, path, chunk_no, substr(text,1,400) AS snip FROM doc_chunks WHERE id=?",
                                     (cid,)).fetchone()
                if r:
                    out.append(dict(r))
            return out[:limit]

    def stats(self):
        c = self.con
        return {
            "knowledge": c.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0],
            "indexed_files": c.execute("SELECT COUNT(*) FROM indexed_files").fetchone()[0],
            "doc_chunks": c.execute("SELECT COUNT(*) FROM doc_chunks").fetchone()[0],
            "conversations": c.execute("SELECT COUNT(*) FROM conversations").fetchone()[0],
            "db_size_mb": round(os.path.getsize(DB_PATH) / 1e6, 1) if os.path.exists(DB_PATH) else 0,
        }

    # ------------------------------------------------ conversations
    def log_conversation(self, user, answer, trace):
        with self.lock:
            self.con.execute("INSERT INTO conversations(ts, user, answer, trace) VALUES(?,?,?,?)",
                             (time.time(), user, answer, json.dumps(trace, default=str)[:200000]))
            self.con.commit()

    def search_conversations(self, query, limit=5):
        like = f"%{query}%"
        return [dict(r) for r in self.con.execute(
            "SELECT ts, user, substr(answer,1,800) AS answer FROM conversations "
            "WHERE user LIKE ? OR answer LIKE ? ORDER BY ts DESC LIMIT ?", (like, like, limit))]


memory = Memory()
