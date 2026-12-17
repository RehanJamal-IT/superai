"""📡 Pulse EA tab - shows what the PulseAgentEA (inside MT5) is doing.

PulseAgentEA v1.20+ writes two files into MT5's shared folder
    %APPDATA%\\MetaQuotes\\Terminal\\Common\\Files\\PulseAgentEA\\
        status.json   - every 30 s: signals per symbol (M15/H1/D1), ADX, RSI, blocks (news / RSI / cooldown), position
        trades.csv    - every closed trade (VIRTUAL in DryRun mode, LIVE for real orders) with the result
This tab only READS those files - it never trades and never changes the EA.
"""
import csv
import datetime as dt
import json
import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT


def pulse_dir():
    """SuperAI's own Pulse engine (tools/pulse.py) writes to data/pulse. The MT5 EA's folder is the fallback."""
    own = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "pulse")
    ea = os.path.join(os.environ.get("APPDATA", ""), "MetaQuotes", "Terminal", "Common", "Files", "PulseAgentEA")
    if os.path.exists(os.path.join(own, "status.json")) or not os.path.exists(os.path.join(ea, "status.json")):
        return own
    return ea


def read_status():
    p = os.path.join(pulse_dir(), "status.json")
    if not os.path.exists(p):
        return None, None
    with open(p, encoding="utf-8", errors="replace") as f:
        return json.load(f), os.path.getmtime(p)


def read_trades():
    p = os.path.join(pulse_dir(), "trades.csv")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8", errors="replace", newline="") as f:
        return [r for r in csv.DictReader(f)]


def _num(x):
    try:
        return float(x)
    except Exception:
        return 0.0


def stats(trades, days=None, mode=None):
    rows = trades
    if mode:
        rows = [r for r in rows if r.get("mode") == mode]
    if days:
        cut = dt.datetime.now() - dt.timedelta(days=days)
        def t(r):
            try:
                return dt.datetime.strptime(r.get("closed", ""), "%Y.%m.%d %H:%M")
            except Exception:
                return dt.datetime.min
        rows = [r for r in rows if t(r) >= cut]
    n = len(rows)
    wins = sum(1 for r in rows if _num(r.get("profit")) > 0)
    total = sum(_num(r.get("profit")) for r in rows)
    gross_w = sum(_num(r.get("profit")) for r in rows if _num(r.get("profit")) > 0)
    gross_l = -sum(_num(r.get("profit")) for r in rows if _num(r.get("profit")) < 0)
    pf = (gross_w / gross_l) if gross_l > 0 else None
    return {"n": n, "wins": wins, "total": total, "pf": pf}


def summary_text():
    """Plain text for the AI (and the chat tool)."""
    st, _ = read_status()
    tr = read_trades()
    if st is None and not tr:
        return "PulseAgentEA files not found - is PulseAgentEA v1.20 running in MT5 with WriteStatusFiles=true?"
    out = []
    if st:
        out.append(f"PulseAgentEA status {st.get('time')} mode {st.get('mode')}; next high-impact news: {st.get('nextNews')}")
        for s in st.get("symbols", []):
            out.append(f"- {s['sym']} {s['bid']}: M15 {s['m15']}, H1 {s['h1']}, D1 {s['d1']}, ADX {s['adx']}, RSI {s['rsi']} "
                       f"-> {s['signal']} ({s['agree']}/3)" + (f" [{s['block']}]" if s.get('block') else "")
                       + (f" | {s['position']}" if s.get('position') else ""))
    for label, d in (("all time", None), ("last 7 days", 7)):
        x = stats(tr, d)
        if x["n"]:
            out.append(f"Results {label}: {x['n']} trades, {x['wins']} wins ({100 * x['wins'] // x['n']}%), "
                       f"total {x['total']:+.2f}, profit factor {x['pf']:.2f}" if x["pf"] else
                       f"Results {label}: {x['n']} trades, {x['wins']} wins, total {x['total']:+.2f}")
    for r in tr[-15:]:
        out.append(f"  {r.get('closed')} {r.get('mode')} {r.get('side')} {r.get('symbol')} {r.get('lot')} "
                   f"{r.get('entry')} -> {r.get('exit')} ({r.get('reason')}) {r.get('profit')}")
    return "\n".join(out)


class PulseTab(QWidget):
    def __init__(self, ask_ai=None):
        super().__init__()
        self.ask_ai = ask_ai
        v = QVBoxLayout(self)

        note = QLabel("📡 Pulse runs INSIDE SuperAI (same logic as PulseAgentEA v1.20: SMA 5/20 on M15+H1+D1, ADX + RSI + "
                      "news filters). By default it makes VIRTUAL trades only, so you can see honestly whether it would "
                      "make money - judge it after 50+ trades / 2+ weeks. Moving-average systems failed honest tests "
                      "before; no profit is guaranteed. Prices: MT5 when open, otherwise Yahoo (delayed).")
        note.setWordWrap(True)
        note.setStyleSheet(f"background:#1d2230;color:{TEXT};padding:8px;border-radius:6px")
        v.addWidget(note)

        top = QHBoxLayout()
        self.head = QLabel("Loading…")
        self.head.setWordWrap(True)
        self.head.setStyleSheet(f"color:{TEXT};font-size:11pt")
        top.addWidget(self.head, 1)
        from PySide6.QtWidgets import QCheckBox
        from core.config import config
        from tools import pulse as PE
        self.PE = PE
        self.on = QCheckBox("📡 Pulse ON")
        self.on.setChecked(bool(PE.S("enabled")))
        self.on.toggled.connect(self._toggle)
        top.addWidget(self.on)
        bs = QPushButton("▶ Scan now"); bs.clicked.connect(self.scan_now); top.addWidget(bs)
        self._jobs = []
        if PE.S("enabled"):
            PE.start()
        b = QPushButton("🔄 Refresh"); b.clicked.connect(self.refresh); top.addWidget(b)
        b2 = QPushButton("🧠 Ask AI about the results")
        b2.clicked.connect(lambda: self.ask_ai and self.ask_ai(
            "Look at my PulseAgentEA results like an honest trading coach. Is there any sign of a real edge, or is it "
            "random / losing? What should I change or should I stop it? Data:\n" + summary_text()))
        top.addWidget(b2)
        v.addLayout(top)

        self.sig = _table(["Symbol", "Price", "M15", "H1", "D1", "ADX", "RSI", "Signal", "Blocked by", "Position"])
        v.addWidget(self.sig, 2)

        self.stats = QLabel("")
        self.stats.setWordWrap(True)
        self.stats.setStyleSheet(f"color:{TEXT};padding:6px 2px;font-size:10.5pt")
        v.addWidget(self.stats)

        self.tr = _table(["Closed", "Mode", "Symbol", "Side", "Lot", "Entry", "Exit", "Reason", "Result"])
        v.addWidget(self.tr, 3)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(10_000)
        self.refresh()

    def _toggle(self, on):
        from core.config import config
        config.set("pulse_enabled", bool(on))
        if on:
            self.PE.start()
            self.scan_now()

    def scan_now(self):
        from ui.autotrade_tab import _bg
        self.head.setText("🔍 Scanning… (first scan can take ~20 s while candles download)")
        self._jobs.append(_bg(self.PE.scan, lambda r: self.refresh()))

    def refresh(self):
        try:
            st, mtime = read_status()
        except Exception as e:
            st, mtime = None, None
            self.head.setText(f"Could not read status.json: {e}")
        if st is None:
            self.head.setText("⏳ No scan yet. Tick <b>📡 Pulse ON</b> or press <b>▶ Scan now</b>. "
                              "(Keep MT5 open for live broker prices.)")
            self.sig.setRowCount(0)
        else:
            age = (dt.datetime.now().timestamp() - mtime) if mtime else 0
            fresh = age < 120
            mode = st.get("mode", "?")
            self.head.setText(
                f"{'🟢' if fresh else '🔴'} <b>{'Running' if fresh else 'NOT updating'}</b> "
                f"(last update {int(age)} s ago) &nbsp;|&nbsp; Mode: <b style='color:{GOLD if mode == 'VIRTUAL' else RED}'>{mode}</b>"
                f" &nbsp;|&nbsp; Next red news: {st.get('nextNews', '-')}"
                + (f" &nbsp;|&nbsp; Prices: {st.get('source')}" if st.get("source") else "")
                + ("" if fresh else "<br><span style='color:#e5484d'>Not scanning - tick 📡 Pulse ON (SuperAI must stay open).</span>"))
            rows = st.get("symbols", [])
            self.sig.setRowCount(len(rows))
            col = lambda d: GREEN if d == "UP" else RED if d == "DOWN" else GREY
            for i, s in enumerate(rows):
                sigc = GREEN if s.get("signal") == "BUY" else RED if s.get("signal") == "SELL" else GREY
                vals = [(s.get("sym"), TEXT, True), (s.get("bid"), TEXT, False),
                        (s.get("m15"), col(s.get("m15")), False), (s.get("h1"), col(s.get("h1")), False),
                        (s.get("d1"), col(s.get("d1")), False), (s.get("adx"), TEXT, False), (s.get("rsi"), TEXT, False),
                        (f"{s.get('signal')} ({s.get('agree')}/3)", sigc, True), (s.get("block") or "-", GOLD if s.get("block") else GREY, False),
                        (s.get("position") or "-", TEXT, False)]
                for j, (t, c, bold) in enumerate(vals):
                    self.sig.setItem(i, j, _item(t, c, bold))
            self.sig.resizeColumnsToContents()

        try:
            tr = read_trades()
        except Exception:
            tr = []
        parts = []
        for label, mode in (("VIRTUAL", "VIRTUAL"), ("LIVE", "LIVE")):
            for span, d in (("all", None), ("7 days", 7)):
                x = stats(tr, d, mode)
                if x["n"]:
                    c = GREEN if x["total"] >= 0 else RED
                    parts.append(f"<b>{label} {span}:</b> {x['n']} trades · {100 * x['wins'] // x['n']}% wins · "
                                 f"<span style='color:{c}'>{x['total']:+.2f}</span>"
                                 + (f" · profit factor {x['pf']:.2f}" if x["pf"] is not None else ""))
        if not parts:
            parts.append("No closed trades yet. Results appear here after the EA closes its first (virtual) trade.")
        else:
            n_all = len(tr)
            if n_all < 50:
                parts.append(f"<span style='color:{GREY}'>Only {n_all} trades so far - too few to judge. Wait for 50+.</span>")
        self.stats.setText("<br>".join(parts))

        last = list(reversed(tr[-40:]))
        self.tr.setRowCount(len(last))
        for i, r in enumerate(last):
            p = _num(r.get("profit"))
            vals = [r.get("closed"), r.get("mode"), r.get("symbol"), r.get("side"), r.get("lot"), r.get("entry"),
                    r.get("exit"), r.get("reason"), f"{p:+.2f}"]
            for j, t in enumerate(vals):
                c = (GREEN if p > 0 else RED if p < 0 else GREY) if j == 8 else (GOLD if j == 1 and t == "VIRTUAL" else TEXT)
                self.tr.setItem(i, j, _item(t, c, j == 8))
        self.tr.resizeColumnsToContents()
