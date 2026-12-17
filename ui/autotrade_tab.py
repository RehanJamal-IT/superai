"""🤖 Auto-Trade tab for the Markets window. Controls SuperAI's MT5/Pepperstone auto-trading."""
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
                               QSpinBox, QDoubleSpinBox, QLineEdit, QFormLayout, QTextBrowser, QGroupBox)

from ui.market_window import GREEN, RED, GOLD, GREY, TEXT
from core.config import config


def _bg(fn, done):
    out = {}

    def work():
        try:
            out["r"] = fn()
        except Exception as e:
            out["r"] = f"error: {e}"
    t = threading.Thread(target=work, daemon=True)
    t.start()
    timer = QTimer()

    def check():
        if not t.is_alive():
            timer.stop()
            done(out.get("r", ""))
    timer.timeout.connect(check)
    timer.start(300)
    return timer


class AutoTradeTab(QWidget):
    def __init__(self):
        super().__init__()
        from tools import autotrade as AT
        self.AT = AT
        self._timers = []
        v = QVBoxLayout(self)

        warn = QLabel("⚠ REAL-MONEY TRADING. Auto-Trade can lose money. Most retail auto-traders lose. "
                      "Keep DEMO-only ON and test for weeks before you ever risk real money. "
                      "This is not financial advice.")
        warn.setWordWrap(True)
        warn.setStyleSheet(f"background:#2a1414;color:{RED};padding:8px;border-radius:6px;font-weight:bold")
        v.addWidget(warn)

        # master switches
        row = QHBoxLayout()
        self.on = QCheckBox("🤖 Auto-Trade ON")
        self.on.setChecked(bool(config.get("autotrade_enabled")))
        self.on.toggled.connect(self.toggle_on)
        self.demo = QCheckBox("DEMO account only (safe)")
        self.demo.setChecked(bool(config.get("autotrade_demo_only", True)))
        self.demo.toggled.connect(lambda b: config.set("autotrade_demo_only", b))
        row.addWidget(self.on); row.addSpacing(20); row.addWidget(self.demo); row.addStretch(1)
        v.addLayout(row)
        self.newsguard = QCheckBox("⛔ Pause around high-impact news")
        self.newsguard.setChecked(bool(config.get("autotrade_news_guard", True)))
        self.newsguard.toggled.connect(lambda b: config.set("autotrade_news_guard", b))
        v.addWidget(self.newsguard)
        self.guard = QLabel("Safety status will show here.")
        self.guard.setWordWrap(True)
        self.guard.setStyleSheet("background:#12161f;color:#cfd6e6;padding:8px;border-radius:6px")
        v.addWidget(self.guard)

        g = QGroupBox("Settings")
        f = QFormLayout(g)
        self.risk = QDoubleSpinBox(); self.risk.setRange(0.1, 5.0); self.risk.setSingleStep(0.1)
        self.risk.setValue(float(config.get("autotrade_risk_pct", 0.5)))
        self.maxloss = QDoubleSpinBox(); self.maxloss.setRange(1.0, 20.0)
        self.maxloss.setValue(float(config.get("autotrade_max_daily_loss_pct", 3.0)))
        self.maxopen = QSpinBox(); self.maxopen.setRange(1, 10)
        self.maxopen.setValue(int(config.get("autotrade_max_open", 2)))
        self.minprob = QSpinBox(); self.minprob.setRange(50, 80)
        self.minprob.setValue(int(config.get("autotrade_min_prob", 65)))
        self.every = QSpinBox(); self.every.setRange(1, 120)
        self.every.setValue(int(config.get("autotrade_every_min", 15)))
        self.syms = QLineEdit(", ".join(config.get("autotrade_symbols") or ["EURUSD", "XAUUSD"]))
        f.addRow("Risk per trade (%)", self.risk)
        f.addRow("Max daily loss (%)", self.maxloss)
        f.addRow("Max open trades", self.maxopen)
        f.addRow("Min confidence (%)", self.minprob)
        f.addRow("Check every (minutes)", self.every)
        f.addRow("Symbols (comma)", self.syms)
        save = QPushButton("💾 Save settings"); save.clicked.connect(self.save)
        f.addRow(save)
        v.addWidget(g)

        row2 = QHBoxLayout()
        b1 = QPushButton("🔍 Scan now"); b1.clicked.connect(self.scan)
        b2 = QPushButton("📊 Refresh status"); b2.clicked.connect(self.status)
        row2.addWidget(b1); row2.addWidget(b2); row2.addStretch(1)
        v.addLayout(row2)

        self.log = QTextBrowser()
        v.addWidget(self.log, 1)

        self.status()
        t = QTimer(self); t.timeout.connect(self.status); t.start(30000)
        self._timers.append(t)
        if config.get("autotrade_enabled"):
            self.AT.start_loop()

    def save(self):
        config.set("autotrade_risk_pct", round(self.risk.value(), 2))
        config.set("autotrade_max_daily_loss_pct", round(self.maxloss.value(), 1))
        config.set("autotrade_max_open", self.maxopen.value())
        config.set("autotrade_min_prob", self.minprob.value())
        config.set("autotrade_every_min", self.every.value())
        syms = [s.strip().upper() for s in self.syms.text().split(",") if s.strip()]
        config.set("autotrade_symbols", syms)
        self.log.append("<b>Settings saved.</b>")

    def toggle_on(self, b):
        config.set("autotrade_enabled", bool(b))
        if b:
            if not self.demo.isChecked():
                self.log.append(f"<span style='color:{RED}'>⚠ LIVE trading enabled. Real money is at risk.</span>")
            self.AT.start_loop()
            self.log.append(f"<span style='color:{GREEN}'>Auto-Trade is ON. It will scan every "
                            f"{self.every.value()} min.</span>")
        else:
            self.log.append("Auto-Trade is OFF. (Open trades are not closed automatically - manage them in MT5.)")

    def scan(self):
        self.log.append("🔍 Scanning…")
        self._timers.append(_bg(self.AT.run_once, lambda r: self.log.append(_esc(r))))

    def status(self):
        self._timers.append(_bg(self.AT.autotrade_status, self._show_status))
        self._timers.append(_bg(self.AT.guards_report, lambda r: self.guard.setText(r)))

    def _show_status(self, r):
        self.log.append("<hr>" + _esc(r))


def _esc(s):
    return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
