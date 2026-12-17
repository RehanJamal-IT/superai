"""
Extra tabs for the Market / Forex desk:
  🧮 Risk  : quick position-size / lot calculator (balance + risk% + stop-loss).
  🎓 Coach : plain-language forex coach, a daily lesson, and a pre-trade discipline checklist.

These are added to MarketWindow and therefore show up in both SuperAI and the
standalone "SuperAI Forex Market System".
"""
import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
                               QComboBox, QLineEdit, QTextBrowser, QCheckBox, QGroupBox, QGridLayout)

from ui.market_window import GREEN, RED, GOLD, GREY, TEXT


def _num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except Exception:
        return None


# ===================================================================== Risk / lot calculator
class RiskTab(QWidget):
    def __init__(self, ask_ai=None):
        super().__init__()
        self.ask_ai = ask_ai
        from tools import market_pro as P
        self.P = P
        v = QVBoxLayout(self)

        intro = QLabel("Quick lot-size calculator. It tells you the exact lot so that if your stop-loss is hit, "
                       "you lose only the % of your account you choose. Golden rule: risk 0.5–1% per trade.")
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{GREY}")
        v.addWidget(intro)

        g = QGroupBox("Your trade")
        f = QFormLayout(g)
        self.sym = QComboBox()
        try:
            for k in P.watchlist():
                self.sym.addItem(P.info(k).get("name", k), k)
        except Exception:
            self.sym.addItem("EURUSD", "EURUSD")
        self.bal = QLineEdit(); self.bal.setPlaceholderText("auto from MT5")
        self.risk = QComboBox(); self.risk.addItems(["0.5", "1", "1.5", "2"]); self.risk.setCurrentText("0.5")
        self.entry = QLineEdit(); self.entry.setPlaceholderText("entry price")
        live = QPushButton("Use live price"); live.clicked.connect(self._live)
        erow = QHBoxLayout(); ew = QWidget(); ew.setLayout(erow)
        erow.addWidget(self.entry, 1); erow.addWidget(live)
        self.sl = QLineEdit(); self.sl.setPlaceholderText("stop-loss price")
        self.tp = QLineEdit(); self.tp.setPlaceholderText("take-profit price (optional)")
        f.addRow("Symbol", self.sym)
        f.addRow("Account balance", self.bal)
        f.addRow("Risk per trade (%)", self.risk)
        f.addRow("Entry price", ew)
        f.addRow("Stop-loss price", self.sl)
        f.addRow("Take-profit (optional)", self.tp)
        go = QPushButton("🧮 Calculate lot size"); go.clicked.connect(self.calc)
        go.setStyleSheet(f"background:{GOLD};color:#111;font-weight:bold;padding:7px")
        f.addRow(go)
        v.addWidget(g)

        self.out = QTextBrowser()
        v.addWidget(self.out, 1)
        self._auto_balance()
        self._show("<span style='color:%s'>Fill the boxes and press Calculate.</span>" % GREY)

    def _auto_balance(self):
        try:
            bal, ccy = self.P.account_balance()
            if bal:
                self.bal.setText(f"{bal:.0f}")
                self._ccy = ccy or ""
        except Exception:
            self._ccy = ""

    def _live(self):
        key = self.sym.currentData()
        try:
            from tools import market as M
            t = M.get_tick(key)
            px = t.get("last") or t.get("ask") or t.get("bid")
            if px:
                self.entry.setText(f"{px:.5f}".rstrip("0").rstrip("."))
        except Exception as e:
            self._show(f"<span style='color:{RED}'>Could not read live price: {e}</span>")

    def _show(self, html):
        self.out.setHtml(f"<div style='font-size:11pt'>{html}</div>")

    def calc(self):
        key = self.sym.currentData()
        bal = _num(self.bal.text())
        risk = _num(self.risk.currentText())
        entry = _num(self.entry.text())
        sl = _num(self.sl.text())
        tp = _num(self.tp.text())
        if not bal:
            self._show(f"<span style='color:{RED}'>Enter your account balance (or open MT5 so I can read it).</span>")
            return
        if not entry or not sl or entry == sl:
            self._show(f"<span style='color:{RED}'>Enter a valid entry price and a stop-loss (different values).</span>")
            return
        lots, note = self.P._lot_size(key, entry, sl, bal, risk)
        risk_money = bal * risk / 100.0
        dist = abs(entry - sl)
        ccy = getattr(self, "_ccy", "") or ""
        rows = [
            f"<tr><td>Risk you accept</td><td><b>{risk:g}%</b> = <b style='color:{GOLD}'>{risk_money:.2f} {ccy}</b></td></tr>",
            f"<tr><td>Stop distance</td><td>{dist:.5f}".rstrip('0').rstrip('.') + "</td></tr>",
            f"<tr><td>Lot size</td><td><b style='color:{GREEN};font-size:14pt'>{lots if lots is not None else '-'}</b></td></tr>",
        ]
        if tp and entry and sl:
            rr = abs(tp - entry) / dist if dist else 0
            rrcol = GREEN if rr >= 1.5 else GOLD if rr >= 1 else RED
            reward = risk_money * rr
            rows.append(f"<tr><td>Reward : risk</td><td><b style='color:{rrcol}'>{rr:.2f} : 1</b> "
                        f"(≈ {reward:.2f} {ccy} if it hits TP)</td></tr>")
            if rr < 1.5:
                rows.append(f"<tr><td></td><td><span style='color:{GOLD}'>⚠ Reward:risk below 1.5 — "
                            f"usually not worth it.</span></td></tr>")
        html = ("<table cellpadding='6' style='border-collapse:collapse'>"
                + "".join(rows) + "</table>"
                + f"<p style='color:{GREY}'>{note}</p>"
                + f"<p style='color:{GREY}'>You place the order yourself in MT5. This is a calculator, not advice.</p>")
        self._show(html)
        if lots and risk and risk > 2:
            self._show(html + f"<p style='color:{RED}'>⚠ Risking more than 2% per trade is dangerous.</p>")


# ===================================================================== Coach + daily lesson + checklist
LESSONS = [
    ("Risk first, profit later", "Decide how much you can lose BEFORE you think about profit. Risk 0.5–1% of your "
     "account per trade. With 10 losing trades in a row at 1% you still keep ~90% of your money — that is how pros survive."),
    ("The stop-loss is not optional", "Every trade gets a stop-loss the moment you open it. The market can gap; news "
     "can spike. Without a stop, one trade can wipe weeks of gains."),
    ("Reward:risk ≥ 1.5", "Only take trades where the target is at least 1.5× your stop distance. Then you can be right "
     "less than half the time and still make money."),
    ("Trade with the trend", "On the higher timeframe (H4/D1), is price making higher highs (up) or lower lows (down)? "
     "Trade in that direction; fighting the trend is the fastest way to lose."),
    ("News moves everything", "Around high-impact news (NFP, CPI, interest-rate decisions) spreads widen and price "
     "spikes both ways, hitting stops. Wait ~30 minutes after the number before trading."),
    ("Revenge trading kills accounts", "After a loss, the urge to 'win it back' leads to bigger, worse trades. After a "
     "loss, take a 30-minute break. Walk away."),
    ("Fewer, better trades", "You do not get paid per trade. Most days the best trade is no trade. Set a daily limit "
     "(e.g. 3 trades) and a daily max loss (e.g. 3%)."),
    ("Let winners run, cut losers", "Move your stop to break-even after the price moves in your favour, take half off "
     "at the first target, and let the rest run. Never move a stop further away to 'give it room'."),
    ("Demo until you are consistent", "Trade demo until you are green over 100+ trades. If you can't make demo money, "
     "real money will only lose faster. There is no rush."),
    ("Position size does the work", "A tiny lot on a 500-pip move beats a huge lot on a 10-pip scalp. Size every trade "
     "from your risk %, not from how confident you feel."),
    ("One setup, mastered", "Pick ONE simple setup (e.g. trend + pullback to a level) and trade only that for months. "
     "Mastery beats variety."),
    ("Journal every trade", "Write down why you entered, your stop, your target, and how you felt. Your journal shows "
     "your real mistakes — fix one at a time."),
]


class CoachTab(QWidget):
    def __init__(self, ask_ai=None):
        super().__init__()
        self.ask_ai = ask_ai
        v = QVBoxLayout(self)

        # ---- daily lesson
        idx = dt.date.today().toordinal() % len(LESSONS)
        self._idx = idx
        self.lesson_box = QGroupBox("🎓 Today's lesson")
        lv = QVBoxLayout(self.lesson_box)
        self.lesson = QLabel(); self.lesson.setWordWrap(True); self.lesson.setTextFormat(Qt.RichText)
        lv.addWidget(self.lesson)
        lr = QHBoxLayout()
        nxt = QPushButton("Next lesson"); nxt.clicked.connect(self._next)
        more = QPushButton("🧠 Explain with a live example"); more.clicked.connect(self._explain)
        lr.addWidget(nxt); lr.addWidget(more); lr.addStretch(1)
        lv.addLayout(lr)
        v.addWidget(self.lesson_box)
        self._render_lesson()

        # ---- ask the coach
        ask = QGroupBox("Ask the coach anything (forex, in simple words)")
        av = QVBoxLayout(ask)
        arow = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("e.g. what is a pip? why did my trade hit the stop?")
        self.q.returnPressed.connect(self._ask)
        b = QPushButton("Ask"); b.clicked.connect(self._ask)
        arow.addWidget(self.q, 1); arow.addWidget(b)
        av.addLayout(arow)
        hint = QLabel("Quick questions:")
        hint.setStyleSheet(f"color:{GREY}")
        av.addWidget(hint)
        qrow = QHBoxLayout()
        for label, prompt in (
                ("Explain pips & lots", "Explain pips, lot size and leverage in very simple words with a GOLD and an "
                                        "EURUSD example, as a kind trading teacher."),
                ("How to set a stop-loss", "Teach me in simple steps how to decide where to put my stop-loss and "
                                           "take-profit, using support/resistance and ATR."),
                ("Make a simple plan", "Give me a simple, safe daily forex routine for a beginner who has a full-time "
                                       "job and trades 1 hour a day."),
        ):
            bb = QPushButton(label)
            bb.clicked.connect(lambda _=False, p=prompt: self._send(p))
            qrow.addWidget(bb)
        av.addLayout(qrow)
        v.addWidget(ask)

        # ---- pre-trade checklist
        chk = QGroupBox("✅ Pre-trade checklist — tick before every trade")
        cv = QVBoxLayout(chk)
        self.checks = []
        for text in ("Trend: I am trading WITH the H4/D1 trend (or a clear reversal)",
                     "Level: price is at a clear support/resistance or key level",
                     "News: no high-impact news in the next 30 minutes",
                     "Risk: my stop-loss is set and I risk ≤ 1% of my account",
                     "Reward: my take-profit is at least 1.5× my stop (R:R ≥ 1.5)"):
            cb = QCheckBox(text)
            self.checks.append(cb)
            cv.addWidget(cb)
        crow = QHBoxLayout()
        go = QPushButton("Check my setup"); go.clicked.connect(self._check)
        rst = QPushButton("Reset"); rst.clicked.connect(self._reset)
        crow.addWidget(go); crow.addWidget(rst); crow.addStretch(1)
        cv.addLayout(crow)
        self.verdict = QLabel(""); self.verdict.setWordWrap(True); self.verdict.setTextFormat(Qt.RichText)
        cv.addWidget(self.verdict)
        v.addWidget(chk)
        v.addStretch(1)

    # lesson
    def _render_lesson(self):
        title, body = LESSONS[self._idx]
        self.lesson.setText(f"<b style='color:{GOLD};font-size:12pt'>{title}</b><br><br>{body}")

    def _next(self):
        self._idx = (self._idx + 1) % len(LESSONS)
        self._render_lesson()

    def _explain(self):
        title, body = LESSONS[self._idx]
        self._send(f"Teach me this trading lesson with a concrete, current example using GOLD or EURUSD, "
                   f"in simple words a beginner understands: '{title} — {body}'")

    # ask
    def _ask(self):
        t = self.q.text().strip()
        if t:
            self._send("As a kind, strict trading coach, answer simply for a beginner: " + t)
            self.q.clear()

    def _send(self, prompt):
        if self.ask_ai:
            self.ask_ai(prompt)
        else:
            self.verdict.setText(f"<span style='color:{GREY}'>AI is not connected in this window.</span>")

    # checklist
    def _reset(self):
        for cb in self.checks:
            cb.setChecked(False)
        self.verdict.setText("")

    def _check(self):
        missing = [cb.text() for cb in self.checks if not cb.isChecked()]
        if not missing:
            self.verdict.setText(f"<span style='color:{GREEN};font-size:12pt'>🟢 All 5 checks pass — this is a "
                                 f"disciplined setup. Size it from your risk %, then take it calmly.</span>")
        else:
            items = "".join(f"<li>{m}</li>" for m in missing)
            self.verdict.setText(f"<span style='color:{RED};font-size:12pt'>🔴 WAIT — fix these first:</span>"
                                 f"<ul style='color:{GOLD}'>{items}</ul>")
