"""
BRAIN LAB - measure, choose and teach your AI brains. Local only (Ollama on this laptop).

  models()            installed Ollama models
  bench(model)        6 quick automatic tests + speed (tokens per second) -> a score you can compare between brains
  set_brain(role, m)  role "main" / "fast" -> saved in SuperAI's config
  recent()            your last SuperAI conversations
  rate(id, good)      thumbs up = saved into aibrain/data/curated.jsonl (the clean material for tuning); thumbs down = saved in bad.jsonl
Honest note: the 6 tests are a sanity check (maths, obeying instructions, JSON, tool calling, Urdu, ffmpeg), not a full benchmark.
"""
import json
import os
import re
import sqlite3
import time

import requests

from core.config import config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "aibrain", "data")


def _url():
    return config["ollama_url"].rstrip("/")


def models():
    r = requests.get(_url() + "/api/tags", timeout=5)
    r.raise_for_status()
    names = sorted(m["name"] for m in r.json().get("models", []))
    # hide helper / old models so the wrong one cannot be tested by mistake (eyes helper, old think/code copies, embeddings)
    return [n for n in names if not any(k in n.lower() for k in ("vision", "-vl", "embed", "aibrain-think", "aibrain-code"))]


def _chat(model, prompt, tools=None, num_predict=500):
    body = {"model": model, "stream": False, "think": False,
            "messages": [{"role": "user", "content": prompt + ("" if ("vision" in model.lower() or "-vl" in model.lower()) else " /no_think")}],
            "options": {"temperature": 0.1, "num_predict": num_predict, "num_ctx": 4096}}
    if tools:
        body["tools"] = tools
    r = requests.post(_url() + "/api/chat", json=body, timeout=300)
    if r.status_code == 400 and "think" in r.text:
        body.pop("think", None)
        r = requests.post(_url() + "/api/chat", json=body, timeout=300)
    r.raise_for_status()
    return r.json()


def _text(j):
    t = (j.get("message") or {}).get("content", "") or ""
    return re.sub(r"<think>.*?</think>", "", t, flags=re.S).strip()


TOOL = [{"type": "function", "function": {"name": "get_weather", "description": "Get the weather of a city",
                                          "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                                                         "required": ["city"]}}}]


def _check_json(t):
    m = re.search(r"\{.*\}", t, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
        return d.get("a") == 2 and d.get("b") == 1
    except Exception:
        return False


TESTS = [
    ("Maths", "What is 17 * 23? Answer with just the number.", None, lambda j, t: "391" in t),
    ("Obeys instruction", "Reply with exactly one word: OK", None, lambda j, t: t.strip(" .!\n").lower() == "ok"),
    ("JSON only", 'Swap the values. Input {"a":1,"b":2}. Return ONLY the JSON.', None, lambda j, t: _check_json(t)),
    ("Tool calling", "What is the weather in Dubai? Use the tool.", TOOL,
     lambda j, t: bool((j.get("message") or {}).get("tool_calls"))),
    ("Urdu", "Translate 'good morning, how are you' into Urdu script. Only the translation.", None,
     lambda j, t: len(re.findall(r"[؀-ۿ]", t)) >= 8),
    ("Thinking (logic)", "A bat and a ball cost 1.10 in total. The bat costs 1.00 more than the ball. How much is the ball in cents? Answer with just the number.", None,
     lambda j, t: re.search(r"\b5\b", t) is not None and "10" not in re.sub(r"\s", "", t)[:3]),
    ("Coding", "Write a Python function is_prime(n). Only the code.", None,
     lambda j, t: "def is_prime" in t and "return" in t),
    ("ffmpeg", "Give ONE ffmpeg command to cut video.mp4 from 10 seconds to 40 seconds into out.mp4. Only the command.", None,
     lambda j, t: "ffmpeg" in t and "-ss" in t and ("40" in t or "-t 30" in t)),
]


def bench(model, progress=None):
    """Returns dict(model, score, total, tps, rows=[(name, ok, secs)])."""
    rows, toks, tsec, why = [], 0, 0.0, {}
    try:
        _chat(model, "hi", num_predict=2)                  # load the model first, so speed is fair
    except Exception as e:
        raise RuntimeError(f"Could not start {model}: {e}")
    for name, prompt, tools, check in TESTS:
        if progress:
            progress(f"{model}: {name} ...")
        t0 = time.time()
        try:
            j = _chat(model, prompt, tools)
            ok = bool(check(j, _text(j)))
            if not ok:
                why[name] = (_text(j) or "(empty answer)" if not (j.get("message") or {}).get("tool_calls") else "(called a tool)")[:90].replace("\n", " ")
            toks += j.get("eval_count", 0) or 0
            tsec += (j.get("eval_duration", 0) or 0) / 1e9
        except Exception as e:
            ok = False
            why[name] = f"error: {e}"[:90]
        rows.append((name, ok, time.time() - t0))
    tps = toks / tsec if tsec > 0 else 0.0
    return {"model": model, "score": sum(1 for r in rows if r[1]), "total": len(rows), "tps": tps, "rows": rows, "why": why}


def bench_text(b):
    lines = [f"{b['model']}:  {b['score']}/{b['total']} correct,  speed {b['tps']:.0f} tokens/sec"]
    for name, ok, secs in b["rows"]:
        lines.append(f"   {'OK  ' if ok else 'FAIL'}  {name}  ({secs:.1f}s)")
        if not ok and b.get("why", {}).get(name):
            lines.append(f"          got: {b['why'][name]}")
    return "\n".join(lines)


def set_brain(role, model):
    key = {"main": "local_model", "fast": "fast_model"}[role]
    config.set(key, model)
    return f"{key} = {model}  (restart SuperAI to use it)"


# ------------------------------------------------------------------ teaching data
def _db():
    for f in ("memory.db", "superai.db"):
        p = os.path.join(ROOT, "data", f)
        if os.path.exists(p):
            return p
    for f in os.listdir(os.path.join(ROOT, "data")):
        if f.endswith(".db"):
            p = os.path.join(ROOT, "data", f)
            try:
                sqlite3.connect(p).execute("SELECT 1 FROM conversations LIMIT 1")
                return p
            except Exception:
                pass
    return None


def recent(n=40):
    p = _db()
    if not p:
        return []
    con = sqlite3.connect(p)
    return [{"id": r[0], "ts": r[1], "user": r[2] or "", "answer": r[3] or ""} for r in con.execute(
        "SELECT id, ts, user, answer FROM conversations ORDER BY ts DESC LIMIT ?", (n,))]


def rate(item, good=True):
    os.makedirs(DATA, exist_ok=True)
    f = os.path.join(DATA, "curated.jsonl" if good else "bad.jsonl")
    line = json.dumps({"messages": [{"role": "user", "content": item["user"][:4000]},
                                    {"role": "assistant", "content": item["answer"][:6000]}]}, ensure_ascii=False)
    if os.path.exists(f) and line in open(f, encoding="utf-8").read():
        return count_curated()
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return count_curated()


def count_curated():
    f = os.path.join(DATA, "curated.jsonl")
    return sum(1 for _ in open(f, encoding="utf-8")) if os.path.exists(f) else 0
