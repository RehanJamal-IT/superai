"""
SuperAI Market Widget - a Windows system-tray app that shows LIVE forex/metal prices near the clock,
updating in the background, with an optional small always-on-top mini-ticker you can park above the
taskbar.

    python market_widget.py           (run from source)
    SuperAI_Market.exe                (standalone, after build_market_widget.bat)

Prices come from SuperAI's market engine (MT5 if the terminal is open, otherwise Yahoo Finance). If
the SuperAI modules aren't available, it falls back to Yahoo Finance directly so the standalone .exe
still works. Data is delayed/indicative, NOT trade-execution quotes.
"""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import core.dbfix  # noqa: F401
except Exception:
    pass

from PySide6.QtCore import Qt, QObject, QPoint, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QPushButton, QTextBrowser, QSystemTrayIcon, QVBoxLayout, QWidget)

GREEN = "#2fcf7a"; RED = "#ff5c6c"; GREY = "#9aa0aa"

_YF = {"EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "JPY=X", "GOLD": "GC=F", "XAUUSD": "GC=F",
       "SILVER": "SI=F", "XAGUSD": "SI=F", "WHEAT": "ZW=F", "BTCUSD": "BTC-USD", "BTC": "BTC-USD",
       "ETHUSD": "ETH-USD", "USOIL": "CL=F", "WTI": "CL=F"}


def _digits(p):
    return 5 if p < 5 else 3 if p < 50 else 2


def _fmt(p):
    return f"{p:,.{_digits(p)}f}"


def _quote(sym):
    """Return (last_price, display_name, source) or (None, sym, 'n/a')."""
    try:
        from tools import market as M
        t = M.get_tick(sym)
        name = (M.symbols().get(M._key(sym), {}) or {}).get("name") or sym
        if t and t.get("last"):
            return float(t["last"]), name, t.get("source", "")
    except Exception:
        pass
    try:                                   # direct Yahoo Finance fallback
        import yfinance as yf
        key = (sym or "").upper().replace("/", "").replace(" ", "")
        yt = _YF.get(key, key + "=X")
        d = yf.Ticker(yt).history(period="1d", interval="1m")
        if len(d):
            return float(d["Close"].iloc[-1]), sym, "yfinance"
    except Exception:
        pass
    return None, sym, "n/a"


def _pos_file():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "SuperAI_Market")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return os.path.join(d, "ticker_pos.json")


class MiniTicker(QWidget):
    """Frameless, always-on-top price strip. Drag it ANYWHERE with the left mouse button; it remembers where
    you left it. A click (without dragging) expands / collapses it."""
    on_click = None

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.lbl = QLabel("…", self)
        self.lbl.setStyleSheet("background:rgba(14,17,22,235);color:#fff;border:1px solid #2c3346;"
                               "border-radius:9px;padding:6px 12px;font-family:Consolas,monospace;font-size:12px;")
        self.lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)     # the whole bar grabs the mouse
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip("Drag to move · click to expand / collapse")
        self._drag = None
        self._press = None
        self.resize(420, 34)
        if not self._restore():
            self.reset_position()

    # ---- position
    def reset_position(self):
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - 440, geo.bottom() - 90)          # bottom-right, above the taskbar
        self._save()

    def _save(self):
        try:
            import json
            with open(_pos_file(), "w", encoding="utf-8") as f:
                json.dump({"x": self.x(), "y": self.y()}, f)
        except Exception:
            pass

    def _restore(self):
        try:
            import json
            with open(_pos_file(), encoding="utf-8") as f:
                d = json.load(f)
            pt = QPoint(int(d["x"]), int(d["y"]))
            if QApplication.screenAt(pt) is None:                # saved screen no longer exists
                return False
            self.move(pt)
            return True
        except Exception:
            return False

    def _clamp(self):
        """Keep the bar fully on a screen (e.g. after it grows when expanded)."""
        try:
            scr = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
            g = scr.availableGeometry()
            x = max(g.left(), min(self.x(), g.right() - self.width()))
            y = max(g.top(), min(self.y(), g.bottom() - self.height()))
            if (x, y) != (self.x(), self.y()):
                self.move(x, y)
        except Exception:
            pass

    def set_text(self, html):
        self.lbl.setText(html); self.lbl.adjustSize(); self.resize(self.lbl.size())
        self._clamp()

    # ---- mouse: drag anywhere, click to expand
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._drag = self._press - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is None:
            return
        self._drag = None
        try:
            moved = (e.globalPosition().toPoint() - self._press).manhattanLength()
        except Exception:
            moved = 99
        if moved < 5:
            if callable(self.on_click):
                self.on_click()
        else:
            self._clamp()
            self._save()


class Bridge(QObject):
    data = Signal(list)       # [(sym, name, price, arrow, color), ...]
    news = Signal(dict)       # {sym: {dir,impact,why,by}}
    tfs = Signal(dict)        # {sym: {rows:[{tf,score,dir}], up, down}}


class MarketTray:
    def __init__(self, app):
        self.app = app
        try:
            from core.config import config
            self.syms = config.get("widget_symbols") or ["EURUSD", "GOLD", "SILVER"]
            self.refresh = int(config.get("widget_refresh_sec", 15) or 15)
        except Exception:
            self.syms, self.refresh = ["EURUSD", "GOLD", "SILVER"], 15
        self.prev = {}
        self.news = {}
        self.tfdata = {}
        try:
            from core.config import config as _cf
            foc = _cf.get("widget_focus") or ["EURUSD", "GOLD"]
        except Exception:
            foc = ["EURUSD", "GOLD"]
        _alias = {"XAUUSD": "GOLD", "XAU": "GOLD"}
        self.focus = [_alias.get(x.upper(), x.upper()) for x in foc]
        self.expanded = False
        self.last_rows = []
        try:
            from core.config import config as _c
            self.news_min = int(_c.get("widget_news_min", 2) or 2)
        except Exception:
            self.news_min = 2
        self.bridge = Bridge()
        self.bridge.data.connect(self._paint)
        self.bridge.news.connect(self._news_paint)
        self.bridge.tfs.connect(self._tf_paint)

        self.tray = QSystemTrayIcon()
        self.tray.setIcon(self._icon(GREY))
        self.tray.setToolTip("SuperAI Market — loading…")
        self.menu = QMenu()
        self.rows = {}
        for s in self.syms:
            a = QAction(f"{s}: …", self.menu); a.setEnabled(False)
            self.menu.addAction(a); self.rows[s] = a
        self.menu.addSeparator()
        self.act_ticker = QAction("Show mini ticker", self.menu, checkable=True)
        self.act_ticker.toggled.connect(self._toggle_ticker)
        self.menu.addAction(self.act_ticker)
        act_reset = QAction("📍 Reset ticker position", self.menu)
        act_reset.triggered.connect(lambda: (self.ticker.reset_position(), self.ticker.show()))
        self.menu.addAction(act_reset)
        act_hint = QAction("📊 Hint & news…", self.menu); act_hint.triggered.connect(self._open_signals)
        self.menu.addAction(act_hint)
        self.act_news = QAction(f"🧠 Auto news hints (every {self.news_min} min)", self.menu, checkable=True)
        self.act_news.setChecked(True); self.act_news.toggled.connect(self._toggle_news)
        self.menu.addAction(self.act_news)
        act_refresh = QAction("Refresh now", self.menu); act_refresh.triggered.connect(self._tick)
        self.menu.addAction(act_refresh)
        self.menu.addSeparator()
        act_quit = QAction("Quit", self.menu); act_quit.triggered.connect(self.app.quit)
        self.menu.addAction(act_quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda r: self.tray.contextMenu().popup(
            QApplication.primaryScreen().availableGeometry().center()) if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

        self.ticker = MiniTicker()
        self.ticker.on_click = self._toggle_expand
        self._busy = False
        self.timer = QTimer(); self.timer.timeout.connect(self._tick); self.timer.start(self.refresh * 1000)
        self._tick()
        self._news_busy = False
        self.news_timer = QTimer(); self.news_timer.timeout.connect(self._news_tick)
        self.news_timer.start(self.news_min * 60 * 1000)
        QTimer.singleShot(4000, self._news_tick)        # first news read shortly after launch
        self._tf_busy = False
        self.tf_timer = QTimer(); self.tf_timer.timeout.connect(self._tf_tick); self.tf_timer.start(60 * 1000)
        QTimer.singleShot(1500, self._tf_tick)          # first timeframe read right after launch

    def _icon(self, color):
        pm = QPixmap(32, 32); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(color)); p.setPen(Qt.NoPen); p.drawEllipse(5, 5, 22, 22)
        p.end()
        return QIcon(pm)

    def _tick(self):
        if self._busy:
            return
        self._busy = True

        def work():
            rows = []
            for s in self.syms:
                price, name, _src = _quote(s)
                if price is None:
                    rows.append((s, name, None, "", GREY)); continue
                old = self.prev.get(s)
                arrow = "▲" if (old is not None and price > old) else "▼" if (old is not None and price < old) else "•"
                color = GREEN if arrow == "▲" else RED if arrow == "▼" else GREY
                self.prev[s] = price
                rows.append((s, name, price, arrow, color))
            self.bridge.data.emit(rows)

        threading.Thread(target=work, daemon=True).start()

    def _paint(self, rows):
        self._busy = False
        self.last_rows = rows
        tip = []
        strip = []
        first_color = GREY
        for i, (s, name, price, arrow, color) in enumerate(rows):
            txt = f"{name}: {_fmt(price)} {arrow}" if price is not None else f"{name}: n/a"
            ni = self.news.get(s)
            tag = ""
            if ni and ni.get("dir") in ("UP", "DOWN"):
                tag = f"   news {'▲' if ni['dir']=='UP' else '▼'} {ni.get('impact','')}"
            self.rows[s].setText(txt + tag)
            tip.append(txt + tag)
            if i == 0:
                first_color = color
            col = {GREEN: GREEN, RED: RED}.get(color, "#d4d7dd")
            top = (f"<span style='color:{col}'>{name} {_fmt(price) if price is not None else 'n/a'} {arrow}</span>"
                   + self._news_badge(s))
            if self.expanded or s.upper() in self.focus:
                strip.append(top + self._tf_html(s))
        self.tray.setIcon(self._icon(first_color))
        self.tray.setToolTip("SuperAI Market\n" + "\n".join(tip))
        hidden = len([r for r in rows if r[0].upper() not in self.focus])
        foot = ""
        if hidden and not self.expanded:
            foot = f"<br><span style='color:#6b7280;font-size:10px'>▸ click for {hidden} more</span>"
        elif hidden and self.expanded:
            foot = "<br><span style='color:#6b7280;font-size:10px'>▾ click to collapse</span>"
        self.ticker.set_text("<br>".join(strip) + foot)

    def _news_badge(self, sym):
        """📰 + number of GOOD news (green) — or red 📰 with minus + number of BAD news. Grey 0 when none/mixed."""
        ni = self.news.get(sym)
        if not ni:
            return ""
        good, bad = int(ni.get("good", 0) or 0), int(ni.get("bad", 0) or 0)
        if good > bad:
            return f"&nbsp;&nbsp;<span style='color:{GREEN}'>📰&nbsp;<b>{good}</b></span>"
        if bad > good:
            return f"&nbsp;&nbsp;<span style='color:{RED}'>📰&nbsp;<b>-{bad}</b></span>"
        return f"&nbsp;&nbsp;<span style='color:{GREY}'>📰&nbsp;0</span>"

    def _toggle_expand(self):
        self.expanded = not self.expanded
        if self.last_rows:
            self._paint(self.last_rows)

    def _tf_html(self, sym):
        """Second line: 5m 15m 30m 1h 1d with score numbers (green = up, red = down) and a down/up count."""
        d = self.tfdata.get(sym)
        if not d:
            return "<br><span style='color:#6b7280;font-size:10px'>timeframes loading…</span>"
        parts = []
        for r in d["rows"]:
            if r["score"] is None:
                parts.append(f"<span style='color:#6b7280'>{r['tf']} n/a</span>")
                continue
            col = GREEN if r["dir"] == "UP" else RED if r["dir"] == "DOWN" else GREY
            parts.append(f"<span style='color:{col}'>{r['tf']}&nbsp;<b>{r['score']:+d}</b></span>")
        cnt = (f"<span style='color:{RED}'>▼{d['down']}</span>&nbsp;"
               f"<span style='color:{GREEN}'>▲{d['up']}</span>")
        return ("<br><span style='font-size:10px'>&nbsp;&nbsp;" + "&nbsp;&nbsp;".join(parts)
                + f"&nbsp;&nbsp;│&nbsp;{cnt}</span>")

    def _tf_tick(self):
        if self._tf_busy:
            return
        self._tf_busy = True

        def work():
            res = {}
            try:
                from tools import signals as S
                for sym in self.syms:
                    try:
                        res[sym] = S.tf_scores(sym)
                    except Exception:
                        pass
            except Exception:
                pass
            self.bridge.tfs.emit(res)

        import threading as _t
        _t.Thread(target=work, daemon=True).start()

    def _tf_paint(self, res):
        self._tf_busy = False
        if res:
            self.tfdata.update(res)
        if self.last_rows:
            self._paint(self.last_rows)

    def _toggle_ticker(self, on):
        self.ticker.setVisible(on)
        if on:
            self.ticker.raise_()

    def _open_signals(self):
        if getattr(self, "sig_win", None) is None:
            self.sig_win = SignalsWindow(self.syms, self.news)
        self.sig_win.show(); self.sig_win.raise_(); self.sig_win.activateWindow()

    def _toggle_news(self, on):
        if on:
            self.news_timer.start(self.news_min * 60 * 1000); self._news_tick()
        else:
            self.news_timer.stop()

    def _news_tick(self):
        if self._news_busy or (hasattr(self, "act_news") and not self.act_news.isChecked()):
            return
        self._news_busy = True

        def work():
            res = {}
            try:
                from tools import signals as S
                for sym in self.syms:
                    try:
                        res[sym] = S.news_impact_ai(sym)
                    except Exception as e:
                        res[sym] = {"dir": "NEUTRAL", "impact": "low", "why": str(e)[:40], "by": "error"}
            except Exception:
                pass
            self.bridge.news.emit(res)

        import threading as _t
        _t.Thread(target=work, daemon=True).start()

    def _news_paint(self, res):
        self._news_busy = False
        if not res:
            return
        for sym, ni in res.items():
            old = self.news.get(sym, {})
            self.news[sym] = ni
            # alert on a NEW high-impact directional read
            if ni.get("impact") == "high" and ni.get("dir") in ("UP", "DOWN") and old.get("dir") != ni.get("dir"):
                arrow = "▲" if ni["dir"] == "UP" else "▼"
                self.tray.showMessage(f"{sym} news {arrow} {ni['dir']}",
                                      f"{ni.get('why','')}\n(technical + news — a lean, not advice)",
                                      QSystemTrayIcon.Information, 6000)
        if self.last_rows:
            self._paint(self.last_rows)      # rebuild tooltip/menu with the new news arrows


class SignalsWindow(QWidget):
    """Per-symbol trade HINT: trend on 5m/15m/30m/1h/1d + news + honest lean (not a prediction)."""
    done = Signal(str, str)      # (hint_text, lean)

    def __init__(self, syms, news_cache=None):
        super().__init__()
        self.news_cache = news_cache if news_cache is not None else {}
        self.setWindowTitle("SuperAI Market — Hint & news")
        self.resize(640, 700)
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        self.combo = QComboBox(); self.combo.addItems(syms)
        self.btn = QPushButton("Read chart + news"); self.btn.clicked.connect(self._go)
        row.addWidget(QLabel("Symbol")); row.addWidget(self.combo, 1); row.addWidget(self.btn)
        v.addLayout(row)
        self.lean = QLabel("—")
        f = QFont(); f.setPointSize(14); f.setBold(True); self.lean.setFont(f)
        v.addWidget(self.lean)
        self.box = QTextBrowser()
        self.box.setStyleSheet("background:#0e1116;color:#d4d7dd;font-family:Segoe UI,Arial,sans-serif;font-size:13px;")
        v.addWidget(self.box, 1)
        warn = QLabel("⚠ Technical lean only — NOT a prediction, NOT financial advice. News can flip it "
                      "instantly. Most retail traders lose. Use demo / micro lots.")
        warn.setWordWrap(True); warn.setStyleSheet("color:#ffb02e;font-size:11px;")
        v.addWidget(warn)
        self.done.connect(self._paint)

    def _go(self):
        sym = self.combo.currentText()
        self.lean.setText("…working…"); self.lean.setStyleSheet("color:#9aa0aa")
        self.box.setPlainText(f"Reading the chart, the value, the trend and the news for {sym} … (the AI part can take a little while)")

        def work():
            try:
                try:
                    from tools import idea_card as IC             # AI trading idea card (news story + plan)
                    i = IC.build_idea(sym, news=self.news_cache.get(sym))
                    self.done.emit(IC.card_html(i), i["label"])
                    return
                except Exception as e0:
                    self._card_err = str(e0)
                try:
                    from tools import chart_reader as CR          # chart value + trend + news + plan
                    r = CR.full_read(sym, news=self.news_cache.get(sym))
                    self.done.emit(r["text"], r["label"])
                except Exception as e1:                           # fall back to trend + news only
                    from tools import signals as S
                    h = S.combined_hint(sym, news=self.news_cache.get(sym))
                    self.done.emit(S.combined_text(h) + f"\n\n(chart reader unavailable: {e1})",
                                   h.get("combined", h.get("lean", "")))
            except Exception as e:
                self.done.emit(f"Could not build hint: {e}", "")

        threading.Thread(target=work, daemon=True).start()

    def _paint(self, text, lean):
        L = (lean or "").upper()
        up = "UP" in L and "DOWN" not in L
        dn = "DOWN" in L and "UP" not in L
        self.lean.setText(("▲ " if up else "▼ " if dn else "• ") + (lean or "—"))
        self.lean.setStyleSheet(f"color:{GREEN if up else RED if dn else GREY}")
        (self.box.setHtml if text.lstrip().startswith("<") else self.box.setPlainText)(text)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)        # keep running in the tray with no window open
    if not QSystemTrayIcon.isSystemTrayAvailable():
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(None, "SuperAI Market", "No system tray available on this system.")
        return
    MarketTray(app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
