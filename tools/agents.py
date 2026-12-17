"""
🤖 Always-on Agents (24/7) - user-defined recurring tasks that SuperAI runs automatically in the
background (while the PC is on and SuperAI is open), logs the result and can alert the phone.

Each job has: a name, an instruction (what to do), a schedule (every N minutes OR daily at HH:MM,
optionally weekdays only), notify-to-phone on/off, and enabled on/off.

Safety: background runs are treated like a PHONE run - SuperAI can READ, MONITOR and REPORT, but
anything that changes things (send e-mail, trade, delete, run commands) is blocked while you are
away, unless you set that action to 'allow' in Settings. Nothing risky happens behind your back.
"""
import json
import os
import threading
import time
import datetime as dt

from core.config import DATA_DIR
from core.runtime import runtime
from tools.registry import tool

STORE = os.path.join(DATA_DIR, "agents.json")
_lock = threading.Lock()


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {"jobs": [], "seeded": False}


def _save(d):
    try:
        json.dump(d, open(STORE, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    except Exception:
        pass


def _seed(d):
    if d.get("seeded"):
        return d
    base = [
        {"name": "Contract expiry watch", "instruction":
         "Use contracts_due() and if any telecom/IT contract is expiring within 3 months or already expired, "
         "list them shortly (provider, number, date) so I can renew in time.",
         "at": "09:00", "every_min": 0, "weekdays_only": True, "notify_phone": True, "enabled": False},
        {"name": "Important emails", "instruction":
         "Check my inbox and tell me ONLY the important/urgent e-mails that need my reply today, very short.",
         "at": "", "every_min": 60, "weekdays_only": True, "notify_phone": True, "enabled": False},
        {"name": "Morning brief", "instruction":
         "Use daily_digest() and give me a short morning brief: meetings, important emails, helpdesk, contracts due.",
         "at": "08:30", "every_min": 0, "weekdays_only": True, "notify_phone": True, "enabled": False},
        {"name": "Job Finder - Malta & Poland (sponsored)", "instruction": "builtin:prepare_applications Malta,Poland",
         "at": "18:00", "every_min": 0, "weekdays_only": False, "notify_phone": True, "enabled": False},
    ]
    nid = 1
    for j in base:
        j["id"] = nid; nid += 1
        j["last_epoch"] = 0; j["last_day"] = ""; j["last_result"] = ""; j["last_run"] = ""
        d["jobs"].append(j)
    d["seeded"] = True
    _save(d)
    return d


def _migrate(d):
    """Upgrade the old 'New IT jobs' agent to the new safe builtin Job Finder (runs once)."""
    changed = False
    for j in d.get("jobs", []):
        instr = (j.get("instruction") or "")
        if instr.startswith("Search for new IT Support") or j.get("name") == "New IT jobs (Malta/Poland)":
            j["name"] = "Job Finder - Malta & Poland (sponsored)"
            j["instruction"] = "builtin:prepare_applications Malta,Poland"
            changed = True
    if changed:
        _save(d)
    return d


def jobs():
    with _lock:
        d = _migrate(_seed(_load()))
        return list(d["jobs"])


def _get(d, jid):
    for j in d["jobs"]:
        if j["id"] == jid:
            return j
    return None


def add_job(name, instruction, every_min=0, at="", weekdays_only=False, notify_phone=True, enabled=True, brain=""):
    with _lock:
        d = _seed(_load())
        nid = max([j["id"] for j in d["jobs"]], default=0) + 1
        d["jobs"].append({"id": nid, "name": name, "instruction": instruction, "every_min": int(every_min or 0),
                          "at": at or "", "weekdays_only": bool(weekdays_only), "notify_phone": bool(notify_phone),
                          "enabled": bool(enabled), "brain": brain or "", "last_epoch": 0, "last_day": "",
                          "last_result": "", "last_run": ""})
        _save(d)
        return nid


def update_job(jid, **f):
    with _lock:
        d = _seed(_load())
        j = _get(d, jid)
        if j:
            for k in ("name", "instruction", "every_min", "at", "weekdays_only", "notify_phone", "enabled", "brain"):
                if k in f:
                    j[k] = f[k]
            _save(d)


def delete_job(jid):
    with _lock:
        d = _seed(_load())
        d["jobs"] = [j for j in d["jobs"] if j["id"] != jid]
        _save(d)


def toggle(jid, on):
    update_job(jid, enabled=bool(on))


def _due(j, now):
    if not j.get("enabled"):
        return False
    if j.get("weekdays_only") and now.weekday() >= 5:
        return False
    em = int(j.get("every_min") or 0)
    if em > 0:
        return (time.time() - float(j.get("last_epoch") or 0)) >= em * 60
    at = (j.get("at") or "").strip()
    if at:
        today = now.strftime("%Y-%m-%d")
        return now.strftime("%H:%M") >= at and j.get("last_day") != today
    return False


def _record(jid, result):
    with _lock:
        d = _seed(_load())
        j = _get(d, jid)
        if j:
            j["last_epoch"] = time.time()
            j["last_day"] = dt.datetime.now().strftime("%Y-%m-%d")
            j["last_run"] = dt.datetime.now().strftime("%d %b %H:%M")
            j["last_result"] = (result or "")[:4000]
            _save(d)


def _run_builtin(cmd):
    """Deterministic background actions (no LLM needed). cmd like 'prepare_applications Malta,Poland'."""
    parts = cmd.split(None, 1)
    name = parts[0].strip()
    arg = parts[1].strip() if len(parts) > 1 else ""
    if name == "prepare_applications":
        from tools import jobs as J
        cs = [c.strip() for c in arg.split(",") if c.strip()] or ["Malta", "Poland"]
        return J.prepare_batch(cs, 5, 50)
    return f"(unknown builtin: {name})"


def run_job(j):
    """Run one job's instruction through a background agent (safe/remote mode). Returns the answer."""
    from core.permissions import remote
    from core.llm import strip_think
    remote.active = True          # thread-local: block side-effects while unattended
    try:
        instr = (j.get("instruction") or "").strip()
        if instr.startswith("builtin:"):
            ans = _run_builtin(instr[len("builtin:"):].strip())
        else:
            from core.agent import Agent
            ans = Agent(source="agent").run(instr)
            ans = strip_think(ans or "")
    except Exception as e:
        ans = f"(agent error: {e})"
    finally:
        try:
            remote.active = False
        except Exception:
            pass
    _record(j["id"], ans)
    if j.get("notify_phone"):
        try:
            from tools import notify
            notify.send(f"🤖 {j['name']}:\n{ans[:1500]}")
        except Exception:
            pass
    runtime.emit("alert", f"🤖 {j['name']} ran.")
    return ans


def run_now(jid):
    d = _seed(_load())
    j = _get(d, jid)
    if not j:
        return "Job not found."
    return run_job(j)


# ------------------------------------------------------------------ background scheduler
_thread = None


class _Sched(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()

    def run(self):
        time.sleep(20)
        while not self.stop.is_set():
            try:
                now = dt.datetime.now()
                for j in jobs():
                    if _due(j, now):
                        run_job(j)
            except Exception as e:
                runtime.emit("error", f"agents: {e}")
            self.stop.wait(45)


def start():
    global _thread
    if _thread is None or not _thread.is_alive():
        _thread = _Sched()
        _thread.start()
    return _thread


# ------------------------------------------------------------------ chat tool
@tool("List the 24/7 background Agents and when they last ran.")
def list_agents():
    out = ["Your 24/7 Agents:"]
    for j in jobs():
        sch = f"every {j['every_min']} min" if j.get("every_min") else (f"daily {j['at']}" if j.get("at") else "manual")
        out.append(f"  {'ON ' if j['enabled'] else 'off'} | {j['name']} ({sch}) | last: {j.get('last_run') or '-'}")
    out.append("Open the 🤖 Agents window to add or change them.")
    return "\n".join(out)


# ------------------------------------------------------------------ run things as their OWN program
def _launch(extra):
    """Spawn agent_worker.py as a separate, detached process with the given extra args. Returns
    'launched' or a short error string. Each worker is its own program with its own AI brain, so the
    main SuperAI stays light and responsive."""
    import subprocess
    import sys
    from core.config import ROOT
    worker = os.path.join(ROOT, "agent_worker.py")
    if not os.path.exists(worker):
        return "agent_worker.py not found - update SuperAI."
    try:
        if getattr(sys, "frozen", False):               # running as SuperAI.exe
            cmd = [sys.executable, "--run-script", worker] + list(extra)
        else:                                           # running from source (.venv)
            pyw = os.path.join(ROOT, ".venv", "Scripts", "pythonw.exe")
            py = pyw if os.path.exists(pyw) else sys.executable
            cmd = [py, worker] + list(extra)
        if os.name == "nt":
            DETACHED = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            subprocess.Popen(cmd, cwd=ROOT, close_fds=True, creationflags=DETACHED)
        else:
            subprocess.Popen(cmd, cwd=ROOT)
        return "launched"
    except Exception as e:
        return f"could not launch: {e}"


def launch_worker(jid):
    """Open ONE agent (from the Agents list) in its own program window."""
    return _launch(["--job", str(jid)])


def launch_task(task, args=None):
    """Open ONE heavy task (see tools/heavy_tasks.TASKS, e.g. 'backtest', 'scan_contracts') in its own
    program window, passing args as JSON."""
    import json
    extra = ["--run", str(task)]
    if args:
        extra += ["--args", json.dumps(args)]
    return _launch(extra)
