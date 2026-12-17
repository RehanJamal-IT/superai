"""
Heavy jobs that can run in their OWN program window (launched via agent_worker.py --run <task>),
so the main SuperAI stays light. Each function may emit progress via runtime.emit and returns a
text result shown in the worker window. These are user-triggered (he clicks a button), so they are
NOT run in remote/safe mode.
"""
from core.runtime import runtime


def backtest(symbol="EURUSD", days=720, best=False):
    from tools import backtest as B
    runtime.emit("status", f"Honest walk-forward test on {symbol} ({days} days)…")
    wf = B.walk_forward(symbol, int(days), 4, bool(best))
    return B.wf_text(wf)


def scan_contracts(days=1825):
    from tools import contracts as C
    runtime.emit("status", "Scanning Outlook for contract / renewal e-mails…")
    new, scanned = C.scan_outlook(int(days))
    return (f"Outlook scan finished: {new} new/updated contract(s) found in {scanned} e-mails.\n"
            "Open IT → Contracts to review them.")


def make_video(project="", voice=None):
    from tools import video_studio as V
    runtime.emit("status", f"Building video '{project}' (voice, slides, subtitles)...")
    return V.make_all(project, voice)


TASKS = {
    "make_video":     {"label": "Video Studio - build video",     "fn": make_video},
    "backtest":       {"label": "Honest backtest (walk-forward)", "fn": backtest},
    "scan_contracts": {"label": "Outlook contract scan",          "fn": scan_contracts},
}
