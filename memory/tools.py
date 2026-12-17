"""Memory tools: remember, recall, learn from the internet, index your files."""
import datetime
import os
import time

from core.permissions import permissions
from core.runtime import runtime
from memory.db import memory
from tools.registry import tool

INDEX_EXT = {".txt", ".md", ".csv", ".log", ".json", ".xml", ".html", ".htm", ".py", ".js", ".ts", ".sql",
             ".pdf", ".docx", ".xlsx", ".pptx", ".ini", ".yaml", ".yml", ".ps1", ".bat", ".mq5", ".mqh", ".cs",
             ".java", ".cpp", ".c", ".h"}
CHUNK = 2000


@tool("Save a fact or information permanently in local memory.",
      {"topic": ("string", "Short topic, e.g. 'Rehan - job search'"), "content": ("string", "What to remember")})
def remember(topic, content):
    kid = memory.add_knowledge(topic, content, source="conversation")
    return f"Remembered (id {kid}): [{topic}]"


@tool("Search local memory: learned knowledge, indexed files and past conversations.",
      {"query": ("string", "What to look for")})
def recall(query):
    out = []
    k = memory.search_knowledge(query, 8)
    if k:
        out.append("KNOWLEDGE:")
        for r in k:
            date = datetime.date.fromtimestamp(r["created"]).isoformat() if r.get("created") else ""
            out.append(f"- (id {r['id']}, {date}, {r.get('source', '')}) [{r['topic']}] {r['content'][:1200]}")
    d = memory.search_docs(query, 8)
    if d:
        out.append("\nYOUR FILES:")
        for r in d:
            out.append(f"- {r['path']} (part {r['chunk_no']}): {r['snip']}")
    c = memory.search_conversations(query, 3)
    if c:
        out.append("\nPAST CHATS:")
        for r in c:
            out.append(f"- {datetime.datetime.fromtimestamp(r['ts']):%Y-%m-%d}: Q: {r['user'][:200]} | A: {r['answer'][:400]}")
    return "\n".join(out) or "Nothing in memory about that yet."


@tool("Forget a knowledge entry by id (from recall).", {"knowledge_id": ("integer", "id")})
def forget(knowledge_id):
    memory.delete_knowledge(int(knowledge_id))
    return f"Forgot knowledge {knowledge_id}"


@tool("Research a topic on the internet (several sources), write organised notes and save them permanently in "
      "local memory so you know it in the future. Use when the user says learn / study / upgrade yourself about X.",
      {"topic": ("string", "What to learn about"), "sources": ("integer", "How many web pages to read (default 6)")})
def research_and_learn(topic, sources=6):
    permissions.require("web", f"Research: {topic}")
    from tools.web import search, page_text
    from core.llm import main_brain
    brain = main_brain()
    runtime.emit("status", f"Researching '{topic}'...")
    results = search(topic, max_results=int(sources or 6) + 4)
    notes, used = [], []
    for r in results:
        if len(used) >= int(sources or 6):
            break
        runtime.check_stop()
        url = r.get("href") or r.get("url")
        try:
            text = page_text(url, 12000)
        except Exception:
            continue
        if len(text) < 400:
            continue
        runtime.emit("status", f"Reading {url}")
        summary = brain.chat([
            {"role": "system", "content": "Extract the important, factual, reusable knowledge as compact bullet notes. "
                                          "Keep numbers, names, dates, steps, code. No filler."},
            {"role": "user", "content": f"Topic: {topic}\nSource: {url}\n\n{text}"}])["content"]
        memory.add_knowledge(topic, summary, source=url)
        notes.append(f"From {url}:\n{summary}")
        used.append(url)
    if not notes:
        return "Could not read any sources for that topic."
    final = brain.chat([
        {"role": "system", "content": "Merge these notes into one well-organised knowledge summary with headings."},
        {"role": "user", "content": "\n\n".join(notes)[:40000]}])["content"]
    memory.add_knowledge(f"{topic} (summary)", final, source="; ".join(used))
    return f"Learned '{topic}' from {len(used)} sources and saved to memory.\n\n{final[:6000]}"


def _file_chunks(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".pdf", ".docx", ".xlsx", ".pptx"):
        from tools.files import extract_text
        text = extract_text(path, 0, 20_000_000)
        for i in range(0, len(text), CHUNK):
            yield text[i:i + CHUNK]
        return
    with open(path, "r", encoding="utf-8", errors="ignore") as f:   # streams - fine for 20GB+
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            yield block


@tool("Index a folder so you can instantly search inside all its documents later with recall(). "
      "Handles very large folders (GBs). Semantic=true also builds AI vectors on the GPU (slower, smarter).",
      {"folder": ("string", "Folder to index"), "semantic": ("boolean", "build AI embeddings too (default false)"),
       "max_file_mb": ("integer", "skip files bigger than this (default 2000)")})
def index_folder(folder, semantic=False, max_file_mb=2000):
    root = permissions.check_path(folder)
    permissions.require("read_files", f"Index {folder}")
    t0, files, chunks, skipped = time.time(), 0, 0, 0
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if not d.startswith((".", "$")) and d not in ("node_modules", "__pycache__")]
        for fn in fns:
            runtime.check_stop()
            p = os.path.join(dp, fn)
            if os.path.splitext(fn)[1].lower() not in INDEX_EXT:
                continue
            try:
                st = os.stat(p)
                if st.st_size > int(max_file_mb or 2000) * 1024 ** 2:
                    skipped += 1
                    continue
                n = memory.index_file(p, _file_chunks(p), st.st_mtime, st.st_size, embed=bool(semantic))
                files += 1
                chunks += n
                if files % 50 == 0:
                    runtime.emit("status", f"Indexed {files} files...")
            except Exception as e:
                skipped += 1
                runtime.emit("error", f"index {p}: {e}")
    return (f"Indexed {files} files ({chunks} new text parts) in {time.time() - t0:.0f}s; skipped {skipped}. "
            f"Memory: {memory.stats()}")


@tool("Show memory statistics.")
def memory_stats():
    return str(memory.stats())
