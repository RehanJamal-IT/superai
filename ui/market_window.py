"""
SuperAI Markets - live trading desk (READ-ONLY: it never places or changes trades).

Tabs
  📊 Dashboard  : every watchlist symbol - live price (every second from MT5), change, bias, trend, levels, likely
                  range, 24h OUTLOOK (direction + %, targets, wrong-if level) and its measured accuracy.
  📈 Chart      : candlesticks M5 / M15 / H1 / H4 / D1 with EMA 20/50/200, Bollinger, support/resistance, pivots,
                  outlook targets, and RSI underneath.
  📰 News       : headlines from 15 websites with good/bad sentiment for the chosen symbol; website ranking;
                  add/remove your own news websites.
  📅 Calendar   : Forex Factory events in Dubai time with countdown (red = less than 30 min) and which symbols move.
  🔔 Alerts     : price alerts (message + beep in SuperAI when the price crosses your level).
  🎯 Accuracy   : how often SuperAI's outlooks were right (graded automatically after 24 h).
  🔗 Correlation: which of your symbols move together or opposite.
"""
import collections
import threading
import time
import datetime as dt

from PySide6.QtCore import Qt, QTimer, QUrl, QRectF, QPointF
from PySide6.QtGui import QPainter, QPicture, QColor, QDesktopServices, QBrush
from PySide6.QtWidgets import (QWidget, QGridLayout, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget,
                               QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit, QDialog,
                               QFormLayout, QDialogButtonBox, QListWidget, QMessageBox, QCheckBox, QFrame,
                               QScrollArea, QAbstractItemView, QSplitter, QTextBrowser)

GREEN, RED, GOLD, GREY, TEXT, BG, PANEL = "#30a46c", "#e5484d", "#d4a017", "#9aa3b8", "#e6e6e6", "#0f1117", "#171a23"
TFS = ["M5", "M15", "H1", "H4", "D1"]
TF_SEC = {"M5": 300, "M15": 900, "H1": 3600, "H4": 14400, "D1": 86400}


def _d(price):
    return 5 if price < 5 else 3 if price < 50 else 2


def _f(x, price):
    return "-" if x is None else f"{x:.{_d(price)}f}"


def _item(text, color=None, bold=False, align=None):
    it = QTableWidgetItem(str(text))
    if color:
        it.setForeground(QBrush(QColor(color)))
    if bold:
        fnt = it.font(); fnt.setBold(True); it.setFont(fnt)
    if align:
        it.setTextAlignment(align)
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


def _table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


# =================================================================== background data
class _Poller(threading.Thread):
    """Prices every second (MT5) / 20 s (Yahoo); analysis + outlook every 60 s; news/calendar from the collector;
    chart bars every 10 s for the symbol shown in the Chart tab."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.data = collections.defaultdict(lambda: collections.deque(maxlen=900))   # 15 min of 1-s points
        self.info = collections.defaultdict(dict)
        self.news, self.events = [], []
        self.chart_req = None          # (key, tf)
        self.chart = None              # dict with df, ind, levels ...
        self.chart_ver = 0
        self.last_analysis = self.last_db = self.last_chart = 0
        self.force_analysis = False

    def run(self):
        from tools import market as M, market_pro as P
        while not self.stop.is_set():
            t0 = time.time()
            keys = P.watchlist()
            slow = False
            for k in keys:
                try:
                    tk = M.get_tick(k)
                    slow = slow or tk["source"].startswith("Yahoo")
                    self.data[k].append((time.time(), tk["last"]))
                    self.info[k].update(price=tk["last"], bid=tk["bid"], ask=tk["ask"], src=tk["source"], err=None)
                except Exception as e:
                    self.info[k]["err"] = str(e)[:90]
            if self.force_analysis or time.time() - self.last_analysis > 60:
                self.force_analysis = False
                self.last_analysis = time.time()
                for k in keys:
                    if self.stop.is_set():
                        return
                    try:
                        a = M.analyse(k)
                        o = P.outlook(k, a)
                        P.log_outlook(o)
                        tf = a["tf"]
                        self.info[k].update(
                            name=a["name"], bias=a["bias"], chg=a.get("change_pct"),
                            trends={t: tf.get(t, {}).get("trend", "-") for t in ("M15", "H1", "H4", "D1")},
                            rsi=tf.get("H1", {}).get("rsi"), res=(a.get("res") or [None])[0],
                            sup=(a.get("sup") or [None])[0], rng=a.get("ranges", {}).get("day"),
                            week=a.get("ranges", {}).get("week"), pivots=a.get("pivots"), outlook=o,
                            acc=P.accuracy(k)["text"])
                    except Exception as e:
                        self.info[k]["err"] = str(e)[:90]
            if time.time() - self.last_db > 30:
                self.last_db = time.time()
                try:
                    self.news = M._news(None, 36, 400)
                    self.events = M._events(3, 72, None)
                except Exception:
                    pass
            req = self.chart_req
            if req and (self.chart is None or (self.chart["key"], self.chart["tf"]) != req
                        or time.time() - self.last_chart > (60 if slow else 10)):
                self.last_chart = time.time()
                try:
                    self._load_chart(M, *req)
                except Exception as e:
                    self.chart = {"key": req[0], "tf": req[1], "error": str(e)}
                    self.chart_ver += 1
            self.stop.wait(max(0.2, (20 if slow else 1) - (time.time() - t0)))

    def _load_chart(self, M, key, tf):
        df, src = M.get_bars(key, tf, 300)
        ind = M.indicators(df)
        c = df["close"]
        mid = c.rolling(20).mean()
        sd = c.rolling(20).std()
        ind["bb_up"], ind["bb_dn"] = mid + 2 * sd, mid - 2 * sd
        price = float(c.iloc[-1])
        res, sup = M.swing_levels(df, price, 300)
        self.chart = {"key": key, "tf": tf, "df": df, "ind": ind, "res": res, "sup": sup, "src": src, "price": price}
        self.chart_ver += 1


# =================================================================== candlesticks
def _make_candles(pg):
    class Candles(pg.GraphicsObject):
        def __init__(self):
            super().__init__()
            self.picture = QPicture()
            self._br = QRectF()

        def set_data(self, x, o, h, l, c, w):
            self.picture = QPicture()
            p = QPainter(self.picture)
            up_pen, dn_pen = pg.mkPen(GREEN), pg.mkPen(RED)
            up_br, dn_br = pg.mkBrush(GREEN), pg.mkBrush(RED)
            for xi, oi, hi, li, ci in zip(x, o, h, l, c):
                up = ci >= oi
                p.setPen(up_pen if up else dn_pen)
                p.drawLine(QPointF(xi, li), QPointF(xi, hi))
                p.setBrush(up_br if up else dn_br)
                body = ci - oi if abs(ci - oi) > 0 else (hi - li) * 0.02 or 1e-9
                p.drawRect(QRectF(xi - w / 2, oi, w, body))
            p.end()
            self.prepareGeometryChange()
            if len(x):
                self._br = QRectF(min(x) - w, min(l), max(x) - min(x) + 2 * w, max(h) - min(l))
            self.update()

        def paint(self, p, *args):
            p.drawPicture(0, 0, self.picture)

        def boundingRect(self):
            return self._br

    return Candles()


# =================================================================== dialogs
class AddSymbolDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        from tools import market_pro as P
        self.setWindowTitle("Add a symbol to the watchlist")
        lay = QFormLayout(self)
        self.preset = QComboBox()
        self.preset.addItem("— custom (type below) —", "")
        for k, v in P.PRESETS.items():
            self.preset.addItem(f"{v['name']}  ({k})", k)
        self.key, self.name, self.mt5, self.yf, self.kw = (QLineEdit() for _ in range(5))
        self.mt5.setPlaceholderText("MT5 name(s) e.g. GBPUSD or US500.cash")
        self.yf.setPlaceholderText("Yahoo ticker e.g. GBPUSD=X, CL=F, BTC-USD, ^GSPC")
        self.kw.setPlaceholderText("news words, comma list e.g. pound, boe, uk")
        lay.addRow("Ready-made", self.preset)
        lay.addRow("Short name", self.key)
        lay.addRow("Display name", self.name)
        lay.addRow("MT5 symbol", self.mt5)
        lay.addRow("Yahoo ticker", self.yf)
        lay.addRow("News keywords", self.kw)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)
        self.preset.currentIndexChanged.connect(self._fill)

    def _fill(self):
        from tools import market_pro as P
        k = self.preset.currentData()
        if k:
            v = P.PRESETS[k]
            self.key.setText(k); self.name.setText(v["name"]); self.mt5.setText(", ".join(v["mt5"]))
            self.yf.setText(v["yf"]); self.kw.setText(", ".join(v["kw"]))

    def values(self):
        return (self.key.text().strip(), self.name.text().strip(), self.mt5.text().strip(), self.yf.text().strip(),
                self.kw.text().strip())


class FeedsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        from core.config import config
        from tools import market as M
        self.setWindowTitle("News websites (RSS)")
        self.resize(700, 480)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("SuperAI reads these websites every 5 minutes. Add any site that has an RSS feed."))
        self.list = QListWidget()
        for n, u in (config.get("market_feeds") or M.DEFAULT_FEEDS):
            self.list.addItem(f"{n} | {u}")
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.n, self.u = QLineEdit(), QLineEdit()
        self.n.setPlaceholderText("Name (e.g. Reuters)")
        self.u.setPlaceholderText("RSS link https://...")
        add = QPushButton("Add")
        add.clicked.connect(self._add)
        rem = QPushButton("Remove selected")
        rem.clicked.connect(lambda: [self.list.takeItem(self.list.row(i)) for i in self.list.selectedItems()])
        reset = QPushButton("Default list")
        reset.clicked.connect(self._reset)
        row.addWidget(self.n, 1); row.addWidget(self.u, 2); row.addWidget(add); row.addWidget(rem); row.addWidget(reset)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _add(self):
        u = self.u.text().strip()
        if u.startswith("http"):
            self.list.addItem(f"{self.n.text().strip() or u.split('/')[2]} | {u}")
            self.n.clear(); self.u.clear()

    def _reset(self):
        from tools import market as M
        self.list.clear()
        for n, u in M.DEFAULT_FEEDS:
            self.list.addItem(f"{n} | {u}")

    def _save(self):
        from core.config import config
        feeds = []
        for i in range(self.list.count()):
            n, _, u = self.list.item(i).text().partition(" | ")
            feeds.append([n.strip(), u.strip()])
        config.set("market_feeds", feeds)
        self.accept()


# =================================================================== main window
class MarketWindow(QWidget):
    def __init__(self, ask_ai=None):
        super().__init__()
        import pyqtgraph as pg
        from tools import market as M, market_pro as P
        M.start_watcher()
        self.pg, self.M, self.P = pg, M, P
        self.ask_ai = ask_ai
        self.setWindowTitle("SuperAI Markets - live trading desk (read-only)")
        self.resize(1400, 900)
        pg.setConfigOptions(antialias=True, background=BG, foreground="#c9d1e0")
        self.setStyleSheet(f"QTableWidget{{background:{PANEL};alternate-background-color:#1c2030;color:{TEXT};"
                           f"gridline-color:#2a2f3d}} QHeaderView::section{{background:#20242f;color:{GREY};"
                           f"border:0;padding:4px}} QFrame#card{{background:{PANEL};border-radius:8px}}")
        lay = QVBoxLayout(self)

        # ---- top bar
        top = QHBoxLayout()
        self.status = QLabel("Connecting to MetaTrader 5 ...")
        self.status.setTextFormat(Qt.RichText)
        top.addWidget(self.status, 1)
        self.live = QLabel("")                       # live market update + Pepperstone status
        self.live.setTextFormat(Qt.RichText)
        top.addWidget(self.live)
        for text, prompt in (
                ("🧠 Full AI analysis", "Use market_snapshot, economic_calendar(24) and market_news for each of my "
                                       "watchlist symbols, then give me for each: trend, key levels, what news can move "
                                       "it today (Dubai time), IF-UP / IF-DOWN scenarios with levels, YOUR prediction "
                                       "for 24h and this week with probability %, and a trade idea or 'no trade' with "
                                       "stop-loss. Mention outlook_accuracy."),
                ("🌅 Morning brief", "Give me my MORNING MARKET BRIEF: use market_sessions, market_snapshot, "
                                    "economic_calendar(16) and outlook_accuracy. Short and clear: 1) what happened "
                                    "overnight, 2) today's key events with Dubai times, 3) per symbol the bias, levels "
                                    "and prediction with %, 4) the best time windows to watch today, 5) risk warning."),
                ("📅 News today", "Use economic_calendar for the next 24 hours and tell me which events can move my "
                                 "watchlist symbols, with Dubai times, what result would push the price up or down."),
                ("⏰ Best times", "Use market_sessions and market_timing for EURUSD and GOLD and tell me the best "
                                 "hours to watch today in Dubai time.")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, p=prompt: self.ask_ai and self.ask_ai(p))
            top.addWidget(b)
        add = QPushButton("➕ Symbol")
        add.clicked.connect(self.add_symbol)
        top.addWidget(add)
        pep = QPushButton("💹 Pepperstone")
        pep.setToolTip("Open Pepperstone MetaTrader 5 (only if it is not already open)")
        pep.clicked.connect(self._open_pepperstone)
        top.addWidget(pep)
        lay.addLayout(top)
        self.sessions = QLabel("")
        self.sessions.setTextFormat(Qt.RichText)
        self.sessions.setStyleSheet(f"color:{GREY}")
        lay.addWidget(self.sessions)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._build_dashboard()
        self._build_chart()
        self._build_news()
        self._build_calendar()
        self._build_alerts()
        self._build_accuracy()
        self._build_correlation()
        self._build_journal()
        self._build_backtest()
        self._build_plan()
        from ui.autotrade_tab import AutoTradeTab
        self.tabs.addTab(AutoTradeTab(), "\U0001F916 Auto-Trade")
        try:
            from ui.pulse_tab import PulseTab
            self.tabs.addTab(PulseTab(self.ask_ai), "📡 Pulse EA")
        except Exception as e:
            print("Pulse EA tab not loaded:", e)
        from ui.market_extras import RiskTab, CoachTab
        self.tabs.addTab(RiskTab(self.ask_ai), "🧮 Risk")
        self.tabs.addTab(CoachTab(self.ask_ai), "🎓 Coach")

        self.poller = _Poller()
        self.poller.start()
        self._chart_ver = -1
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.slow_timer = QTimer(self)
        self.slow_timer.timeout.connect(self.refresh_slow)
        self.slow_timer.start(15000)
        QTimer.singleShot(2500, self.refresh_slow)
        self.tabs.currentChanged.connect(lambda _: self.refresh_slow())

        # live market update while this window is open (news + calendar), Pepperstone auto-open
        self._collecting = False
        self._live_result = None
        self._live_last = self._last_cal = 0.0
        self._pep_text = ""
        self.live_timer = QTimer(self)
        self.live_timer.timeout.connect(self._collect_now)

    # ------------------------------------------------------------------ dashboard
    def _build_dashboard(self):
        self.dash = QWidget()
        self.dash_grid = QGridLayout(self.dash)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.dash)
        self.tabs.addTab(scroll, "📊 Dashboard")
        self.cards = {}
        self._fill_dashboard()

    def _fill_dashboard(self):
        pg = self.pg
        while self.dash_grid.count():
            w = self.dash_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.cards = {}
        keys = self.P.watchlist()
        cols = 2 if len(keys) <= 4 else 3
        for i, k in enumerate(keys):
            card = QFrame()
            card.setObjectName("card")
            v = QVBoxLayout(card)
            head = QHBoxLayout()
            title = QLabel(k)
            title.setTextFormat(Qt.RichText)
            head.addWidget(title, 1)
            for txt, fn in (("📈", lambda _=False, kk=k: self.show_chart(kk)),
                            ("🧠", lambda _=False, kk=k: self.ask_ai and self.ask_ai(
                                f"Use market_deep_dive('{kk}') and market_outlook('{kk}'), then give me the full "
                                f"picture for {kk}: trend, levels, news, your 24h and weekly prediction with %, and a "
                                f"trade idea with entry, stop-loss and take-profit (risk 1%) or 'no trade'.")),
                            ("🧭", lambda _=False, kk=k: self.show_plan(kk)),
                            ("🔔", lambda _=False, kk=k: self.alert_for(kk)),
                            ("✕", lambda _=False, kk=k: self.remove_symbol(kk))):
                b = QPushButton(txt)
                b.setFixedWidth(34)
                b.clicked.connect(fn)
                head.addWidget(b)
            v.addLayout(head)
            body = QLabel("loading…")
            body.setTextFormat(Qt.RichText)
            body.setWordWrap(True)
            body.setStyleSheet("font-size:10pt")
            v.addWidget(body)
            plot = pg.PlotWidget(axisItems={"bottom": pg.DateAxisItem()})
            plot.setMinimumHeight(170)
            plot.showGrid(x=True, y=True, alpha=0.15)
            curve = plot.plot(pen=pg.mkPen(GOLD, width=2))
            r_line = plot.addLine(y=0, pen=pg.mkPen(RED, style=Qt.DashLine))
            s_line = plot.addLine(y=0, pen=pg.mkPen(GREEN, style=Qt.DashLine))
            r_line.hide(); s_line.hide()
            v.addWidget(plot, 1)
            self.dash_grid.addWidget(card, i // cols, i % cols)
            self.cards[k] = {"title": title, "body": body, "curve": curve, "lines": (r_line, s_line)}

    def _update_dashboard(self):
        src = ""
        for k, c in self.cards.items():
            info = self.poller.info.get(k, {})
            pts = list(self.poller.data.get(k, []))
            if pts:
                c["curve"].setData([p[0] for p in pts], [p[1] for p in pts])
            price = info.get("price")
            name = info.get("name") or self.P.info(k).get("name", k)
            if price is None:
                c["title"].setText(f"<b style='font-size:12pt'>{name}</b>")
                c["body"].setText(info.get("err") or "loading…")
                continue
            src = info.get("src", src)
            chg = info.get("chg")
            col = GREEN if (chg or 0) >= 0 else RED
            spread = ""
            if info.get("bid") and info.get("ask"):
                spread = f" &nbsp;<small style='color:{GREY}'>bid {_f(info['bid'], price)} / ask {_f(info['ask'], price)}</small>"
            c["title"].setText(f"<b style='font-size:12pt'>{name}</b> &nbsp; <b style='font-size:15pt'>{_f(price, price)}</b>"
                               + (f" &nbsp;<span style='color:{col}'>{chg:+.2f}%</span>" if chg is not None else "")
                               + spread)
            bias = info.get("bias", "…")
            bcol = GREEN if "BULL" in bias else RED if "BEAR" in bias else GREY
            tr = info.get("trends") or {}
            tcol = lambda s: GREEN if "UP" in s else RED if "DOWN" in s else GREY
            trends = " · ".join(f"{t} <span style='color:{tcol(v)}'>{v}</span>" for t, v in tr.items())
            html = f"bias <b style='color:{bcol}'>{bias}</b> &nbsp; {trends}"
            if info.get("rsi") is not None:
                html += f" &nbsp; RSI {info['rsi']:.0f}"
            lv = []
            if info.get("res"):
                lv.append(f"resistance <b style='color:{RED}'>{_f(info['res'], price)}</b>")
            if info.get("sup"):
                lv.append(f"support <b style='color:{GREEN}'>{_f(info['sup'], price)}</b>")
            if info.get("rng"):
                lv.append(f"today likely {_f(info['rng'][0], price)}–{_f(info['rng'][1], price)}")
            if info.get("week"):
                lv.append(f"week {_f(info['week'][0], price)}–{_f(info['week'][1], price)}")
            if lv:
                html += "<br>" + " &nbsp;|&nbsp; ".join(lv)
            o = info.get("outlook")
            if o:
                ocol = GREEN if o["direction"] == "UP" else RED if o["direction"] == "DOWN" else GOLD
                if o["direction"] == "RANGE":
                    lvl = f"between {_f(o['target2'], price)} and {_f(o['target1'], price)}"
                else:
                    lvl = (f"targets {_f(o['target1'], price)} / {_f(o['target2'], price)}, "
                           f"wrong if {_f(o['invalidation'], price)}")
                html += (f"<br>🔮 Outlook 24h: <b style='color:{ocol}'>{o['direction']} {o['confidence']}%</b> "
                         f"&nbsp; {lvl} &nbsp; <small style='color:{GREY}'>news {o['news']:+d} · accuracy "
                         f"{info.get('acc', '-')}</small>")
                if o.get("events"):
                    e = o["events"][0]
                    html += f"<br><span style='color:{RED}'>⚠ {self.M._dubai(e[2])} {e[1]} {e[0]} - expect a big move</span>"
            c["body"].setText(html)
            for ln, val in zip(c["lines"], (info.get("res"), info.get("sup"))):
                if val and abs(val - price) / price < 0.01:
                    ln.setValue(val); ln.show()
                else:
                    ln.hide()
        live = src.startswith("MT5")
        self.status.setText((f"<b style='color:{GREEN}'>🟢 LIVE</b> from {src.split()[0]} (every second)") if live else
                            f"<b style='color:{GOLD}'>🟡 MetaTrader 5 not running</b> - delayed Yahoo prices (every 20 s). "
                            "Open your Pepperstone MT5 and log in for live ticks.")

    # ------------------------------------------------------------------ chart
    def _build_chart(self):
        pg = self.pg
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.chart_sym = QComboBox()
        self.chart_tf = QComboBox()
        self.chart_tf.addItems(TFS)
        self.chart_tf.setCurrentText("H1")
        self.chk_ema = QCheckBox("EMA 20/50/200"); self.chk_ema.setChecked(True)
        self.chk_bb = QCheckBox("Bollinger"); self.chk_bb.setChecked(False)
        self.chk_lv = QCheckBox("Levels + outlook"); self.chk_lv.setChecked(True)
        self.chart_info = QLabel("")
        self.chart_info.setTextFormat(Qt.RichText)
        for wd in (QLabel("Symbol"), self.chart_sym, QLabel("Timeframe"), self.chart_tf, self.chk_ema, self.chk_bb,
                   self.chk_lv):
            row.addWidget(wd)
        row.addWidget(self.chart_info, 1)
        v.addLayout(row)
        self.price_plot = pg.PlotWidget(axisItems={"bottom": pg.DateAxisItem()})
        self.price_plot.showGrid(x=True, y=True, alpha=0.15)
        self.rsi_plot = pg.PlotWidget(axisItems={"bottom": pg.DateAxisItem()})
        self.rsi_plot.setMaximumHeight(170)
        self.rsi_plot.setYRange(0, 100)
        self.rsi_plot.showGrid(x=True, y=True, alpha=0.15)
        self.rsi_plot.setXLink(self.price_plot)
        for lvl, col in ((70, RED), (30, GREEN)):
            self.rsi_plot.addLine(y=lvl, pen=pg.mkPen(col, style=Qt.DashLine))
        self.rsi_curve = self.rsi_plot.plot(pen=pg.mkPen("#8e7cc3", width=1.5))
        self.candles = _make_candles(pg)
        self.price_plot.addItem(self.candles)
        self.ema_curves = [self.price_plot.plot(pen=pg.mkPen(c, width=1.3)) for c in ("#4ea1ff", GOLD, "#b48cff")]
        self.bb_curves = [self.price_plot.plot(pen=pg.mkPen(GREY, style=Qt.DashLine)) for _ in range(2)]
        self.level_lines = []
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.price_plot)
        split.addWidget(self.rsi_plot)
        split.setSizes([650, 170])
        v.addWidget(split, 1)
        v.addWidget(QLabel("<small>EMA blue 20 · gold 50 · purple 200 &nbsp;|&nbsp; red dashed = resistance / pivot R, "
                           "green dashed = support / pivot S &nbsp;|&nbsp; dotted = outlook target (green) and "
                           "wrong-if level (red)</small>"))
        self.tabs.addTab(w, "📈 Chart")
        self._fill_symbol_combo(self.chart_sym)
        self.chart_sym.currentIndexChanged.connect(self._chart_request)
        self.chart_tf.currentIndexChanged.connect(self._chart_request)
        for chk in (self.chk_ema, self.chk_bb, self.chk_lv):
            chk.stateChanged.connect(lambda _: self._draw_chart(force=True))

    def _fill_symbol_combo(self, combo):
        cur = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for k in self.P.watchlist():
            combo.addItem(self.P.info(k).get("name", k), k)
        if cur:
            i = combo.findData(cur)
            if i >= 0:
                combo.setCurrentIndex(i)
        combo.blockSignals(False)

    def _chart_request(self, *_):
        k = self.chart_sym.currentData()
        if k:
            self.poller.chart_req = (k, self.chart_tf.currentText())
            self.chart_info.setText("loading chart…")

    def show_chart(self, key):
        i = self.chart_sym.findData(key)
        if i >= 0:
            self.chart_sym.setCurrentIndex(i)
        self.tabs.setCurrentIndex(1)
        self._chart_request()

    def _draw_chart(self, force=False):
        pg = self.pg
        ch = self.poller.chart
        if ch is None or (not force and self.poller.chart_ver == self._chart_ver):
            return
        self._chart_ver = self.poller.chart_ver
        if "error" in ch:
            self.chart_info.setText(f"<span style='color:{RED}'>{ch['error']}</span>")
            return
        df, ind = ch["df"], ch["ind"]
        x = [t.timestamp() for t in df.index]
        w = TF_SEC.get(ch["tf"], 3600) * 0.7
        self.candles.set_data(x, df["open"].values, df["high"].values, df["low"].values, df["close"].values, w)
        for curve, col in zip(self.ema_curves, ("ema20", "ema50", "ema200")):
            curve.setData(x, ind[col].values) if self.chk_ema.isChecked() else curve.clear()
        for curve, col in zip(self.bb_curves, ("bb_up", "bb_dn")):
            if self.chk_bb.isChecked():
                y = ind[col].values
                mask = ~(y != y)               # drop NaN
                curve.setData([a for a, m in zip(x, mask) if m], y[mask])
            else:
                curve.clear()
        self.rsi_curve.setData(x, ind["rsi"].fillna(50).values)
        for ln in self.level_lines:
            self.price_plot.removeItem(ln)
        self.level_lines = []
        price = ch["price"]
        info = self.poller.info.get(ch["key"], {})
        if self.chk_lv.isChecked():
            lines = [(v, RED, "R", Qt.DashLine) for v in ch["res"][:2]] + [(v, GREEN, "S", Qt.DashLine) for v in ch["sup"][:2]]
            pv = info.get("pivots") or {}
            for name, val in pv.items():
                lines.append((val, RED if name.startswith("R") else GREEN if name.startswith("S") else GREY,
                              f"pivot {name}", Qt.DotLine))
            o = info.get("outlook")
            if o and o["direction"] != "RANGE":
                lines.append((o["target1"], GREEN, f"target {o['direction']}", Qt.DotLine))
                if o.get("invalidation"):
                    lines.append((o["invalidation"], RED, "wrong if", Qt.DotLine))
            plan = getattr(self, "plan", None)
            if plan and plan["key"] == ch["key"] and plan["setups"]:
                s = plan["setups"][0]
                lines += [(s["entry"], GOLD, f"▶ {s['order']}", Qt.SolidLine), (s["sl"], RED, "STOP-LOSS", Qt.SolidLine),
                          (s["tp1"], GREEN, "TP1", Qt.SolidLine), (s["tp2"], GREEN, "TP2", Qt.SolidLine)]
                if len(plan["setups"]) > 1:
                    b = plan["setups"][1]
                    lines.append((b["entry"], GOLD, f"plan B {b['order']}", Qt.DashDotLine))
            lo, hi = float(df["low"].min()), float(df["high"].max())
            span = hi - lo
            for val, col, label, style in lines:
                if val is None or not (lo - span * 0.3 <= val <= hi + span * 0.3):
                    continue
                ln = pg.InfiniteLine(pos=val, angle=0, pen=pg.mkPen(col, style=style),
                                     label=f"{label} {_f(val, price)}",
                                     labelOpts={"position": 0.04, "color": col, "anchors": [(0, 1), (0, 1)]})
                self.price_plot.addItem(ln)
                self.level_lines.append(ln)
        last = ind.iloc[-1]
        trend, score, _ = self.M.trend(df)
        tcol = GREEN if score > 1 else RED if score < -1 else GREY
        self.chart_info.setText(f"<b>{_f(price, price)}</b> &nbsp; {ch['tf']} trend <b style='color:{tcol}'>{trend}</b>"
                                f" &nbsp; RSI {last.rsi:.0f} &nbsp; ATR {_f(last.atr, price)} &nbsp; "
                                f"<small style='color:{GREY}'>{ch['src']} · updated {time.strftime('%H:%M:%S')}</small>")
        if force is False and getattr(self, "_autorange_for", None) != (ch["key"], ch["tf"]):
            self._autorange_for = (ch["key"], ch["tf"])
            self.price_plot.enableAutoRange()
            self.price_plot.setXRange(x[max(0, len(x) - 150)], x[-1] + w * 3)

    # ------------------------------------------------------------------ news
    def _build_news(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.news_sym = QComboBox()
        row.addWidget(QLabel("Headlines for"))
        row.addWidget(self.news_sym)
        self.news_sent = QLabel("")
        self.news_sent.setTextFormat(Qt.RichText)
        row.addWidget(self.news_sent, 1)
        b = QPushButton("🧠 What does this news mean?")
        b.clicked.connect(lambda: self.ask_ai and self.ask_ai(
            f"Use market_news('{self.news_sym.currentData() or 'GOLD'}', 12) and explain which headlines matter for "
            f"the price, why (simple words) and whether together they push it up or down today."))
        row.addWidget(b)
        feeds = QPushButton("🌐 News websites…")
        feeds.clicked.connect(lambda: FeedsDialog(self).exec())
        row.addWidget(feeds)
        v.addLayout(row)
        self.news_table = _table(["Dubai time", "Source", "±", "Headline (double-click to open)"])
        self.news_table.cellDoubleClicked.connect(self._open_news)
        v.addWidget(self.news_table, 1)
        self.src_label = QLabel("")
        self.src_label.setWordWrap(True)
        self.src_label.setStyleSheet(f"color:{GREY}")
        v.addWidget(self.src_label)
        self.tabs.addTab(w, "📰 News")
        self.news_sym.addItem("All news", "")
        for k in self.P.watchlist():
            self.news_sym.addItem(self.P.info(k).get("name", k), k)
        self.news_sym.currentIndexChanged.connect(lambda _: self._update_news())

    def _open_news(self, row, _col):
        it = self.news_table.item(row, 3)
        if it and it.data(Qt.UserRole):
            QDesktopServices.openUrl(QUrl(it.data(Qt.UserRole)))

    def _update_news(self):
        key = self.news_sym.currentData()
        rows = self.poller.news
        if key:
            kw = self.P.info(key).get("kw") or [key.lower()]
            rows = [r for r in rows if any(k in r[2].lower() for k in kw)]
        rows = rows[:150]
        t = self.news_table
        t.setRowCount(len(rows))
        total = 0
        for i, (pub, src, title, link, _h) in enumerate(rows):
            s = self.P.headline_score(key, title) if key else 0
            total += s if time.time() - pub < 12 * 3600 else 0
            t.setItem(i, 0, _item(self.M._dubai(pub)))
            t.setItem(i, 1, _item(src, GREY))
            t.setItem(i, 2, _item({1: "▲", -1: "▼"}.get(s, "·"), GREEN if s > 0 else RED if s < 0 else GREY, True))
            it = _item(title)
            it.setData(Qt.UserRole, link)
            t.setItem(i, 3, it)
        if key:
            total = max(-3, min(3, total))
            col = GREEN if total > 0 else RED if total < 0 else GREY
            self.news_sent.setText(f"&nbsp; news sentiment (12 h): <b style='color:{col}'>{total:+d}</b> "
                                   f"<small>(▲ good for the price, ▼ bad)</small>")
        else:
            self.news_sent.setText(f"&nbsp; {len(rows)} headlines (36 h)")

    def _update_sources(self):
        try:
            rep = self.M.news_sources_report().splitlines()[1:]
            self.src_label.setText("Best websites: " + " · ".join(r.lstrip("- ").split(" | ")[0] for r in rep[:8]))
        except Exception:
            pass

    # ------------------------------------------------------------------ calendar
    def _build_calendar(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.cal_medium = QCheckBox("show Medium impact too")
        self.cal_medium.stateChanged.connect(lambda _: self._update_calendar())
        row.addWidget(self.cal_medium)
        row.addStretch(1)
        b = QPushButton("🧠 Explain today's events")
        b.clicked.connect(lambda: self.ask_ai and self.ask_ai(
            "Use economic_calendar(24, 'High,Medium') and for each important event tell me (Dubai time) what it is, "
            "what result would make the dollar stronger/weaker and how EUR/USD, gold, silver and wheat would "
            "probably react."))
        row.addWidget(b)
        v.addLayout(row)
        self.cal_table = _table(["Dubai time", "In", "Ccy", "Impact", "Event", "Forecast", "Previous", "Moves"])
        v.addWidget(self.cal_table, 1)
        self.tabs.addTab(w, "📅 Calendar")

    def _update_calendar(self):
        imp = ("High", "Medium") if self.cal_medium.isChecked() else ("High",)
        rows = [e for e in self.poller.events if e[3] in imp]
        by_ccy = {}
        for k in self.P.watchlist():
            for c in self.P.info(k).get("ccy", []):
                by_ccy.setdefault(c, []).append(self.P.info(k).get("name", k))
        now = time.time()
        t = self.cal_table
        t.setRowCount(len(rows))
        for i, (title, ccy, ts, im, fc, prev) in enumerate(rows):
            mins = (ts - now) / 60
            if mins < -1:
                when, col = "done", GREY
            elif mins < 30:
                when, col = f"{int(max(mins, 0))} min", RED
            else:
                when, col = f"{int(mins // 60)}h {int(mins % 60):02d}m", None
            t.setItem(i, 0, _item(self.M._dubai(ts), col))
            t.setItem(i, 1, _item(when, col, bool(col == RED)))
            t.setItem(i, 2, _item(ccy, col))
            t.setItem(i, 3, _item(im, RED if im == "High" else GOLD))
            t.setItem(i, 4, _item(title, col, bool(col == RED)))
            t.setItem(i, 5, _item(fc or "-"))
            t.setItem(i, 6, _item(prev or "-"))
            t.setItem(i, 7, _item(", ".join(by_ccy.get(ccy, [])) or "-", GREY))

    # ------------------------------------------------------------------ alerts
    def _build_alerts(self):
        w = QWidget()
        v = QVBoxLayout(w)
        form = QHBoxLayout()
        self.al_sym = QComboBox()
        self._fill_symbol_combo(self.al_sym)
        self.al_cond = QComboBox()
        self.al_cond.addItems(["auto", "above", "below"])
        self.al_level = QLineEdit()
        self.al_level.setPlaceholderText("price level")
        self.al_note = QLineEdit()
        self.al_note.setPlaceholderText("note (optional)")
        add = QPushButton("🔔 Add alert")
        add.clicked.connect(self._add_alert)
        for wd in (QLabel("Symbol"), self.al_sym, self.al_cond, self.al_level, self.al_note, add):
            form.addWidget(wd)
        v.addLayout(form)
        v.addWidget(QLabel("When the price crosses your level SuperAI shows a message in the chat and beeps "
                           "(works while SuperAI is open; checks every 3 s with MT5)."))
        self.al_table = _table(["#", "Symbol", "When", "Level", "Note", "Created", "Triggered"])
        v.addWidget(self.al_table, 1)
        row = QHBoxLayout()
        rem = QPushButton("Delete selected alert")
        rem.clicked.connect(self._del_alert)
        row.addWidget(rem)
        row.addStretch(1)
        v.addLayout(row)
        self.tabs.addTab(w, "🔔 Alerts")
        self.al_sym.currentIndexChanged.connect(self._prefill_alert)

    def _prefill_alert(self, *_):
        p = self.poller.info.get(self.al_sym.currentData(), {}).get("price")
        if p:
            self.al_level.setText(_f(p, p))

    def alert_for(self, key):
        i = self.al_sym.findData(key)
        if i >= 0:
            self.al_sym.setCurrentIndex(i)
        self._prefill_alert()
        self.tabs.setCurrentIndex(4)
        self.al_level.setFocus()

    def _add_alert(self):
        try:
            aid, cond, price = self.P.add_alert(self.al_sym.currentData(), float(self.al_level.text().replace(",", "")),
                                                self.al_cond.currentText(), self.al_note.text().strip())
            self.P.start()
            self.al_note.clear()
            self._update_alerts()
        except Exception as e:
            QMessageBox.warning(self, "Alert", f"Could not add the alert: {e}")

    def _del_alert(self):
        r = self.al_table.currentRow()
        if r >= 0 and self.al_table.item(r, 0):
            self.P.delete_alert(int(self.al_table.item(r, 0).text()))
            self._update_alerts()

    def _update_alerts(self):
        rows = self.P.alerts(False)[:100]
        t = self.al_table
        t.setRowCount(len(rows))
        for i, (aid, k, cond, lvl, note, created, trig, pthen) in enumerate(rows):
            col = GREY if trig else None
            t.setItem(i, 0, _item(aid, col))
            t.setItem(i, 1, _item(self.P.info(k).get("name", k), col))
            t.setItem(i, 2, _item(cond, col))
            t.setItem(i, 3, _item(_f(lvl, lvl), col, not trig))
            t.setItem(i, 4, _item(note or "", col))
            t.setItem(i, 5, _item(self.M._dubai(created), col))
            t.setItem(i, 6, _item(f"✓ {self.M._dubai(trig)} at {_f(pthen, pthen)}" if trig else "active",
                                  GREEN if trig else GOLD))

    # ------------------------------------------------------------------ accuracy
    def _build_accuracy(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("Every outlook is saved (max one per symbol every 4 h) and graded 24 h later from real prices: "
                           "UP/DOWN = HIT if the target was reached before the 'wrong if' level (or it closed the "
                           "right way); RANGE = HIT if the price ended inside the expected band."))
        self.acc_sum = _table(["Symbol", "Outlook now", "Correct", "UP", "DOWN", "RANGE", "Waiting"])
        self.acc_sum.setMaximumHeight(230)
        v.addWidget(self.acc_sum)
        self.acc_list = _table(["Made (Dubai)", "Symbol", "Outlook", "From", "Target", "Wrong if", "Result", "24h move"])
        v.addWidget(self.acc_list, 1)
        self.tabs.addTab(w, "🎯 Accuracy")

    def _update_accuracy(self):
        keys = self.P.watchlist()
        t = self.acc_sum
        t.setRowCount(len(keys))
        for i, k in enumerate(keys):
            a = self.P.accuracy(k)
            o = self.poller.info.get(k, {}).get("outlook")
            t.setItem(i, 0, _item(self.P.info(k).get("name", k), bold=True))
            t.setItem(i, 1, _item(f"{o['direction']} {o['confidence']}%" if o else "…",
                                  (GREEN if o["direction"] == "UP" else RED if o["direction"] == "DOWN" else GOLD) if o else None))
            pct = a["pct"]
            t.setItem(i, 2, _item(f"{a['hits']}/{a['total']}" + (f"  ({pct:.0f}%)" if pct is not None else ""),
                                  GREEN if (pct or 0) >= 55 else RED if pct is not None else GREY, True))
            for j, d in enumerate(("UP", "DOWN", "RANGE")):
                h, n = a["by_dir"].get(d, (0, 0))
                t.setItem(i, 3 + j, _item(f"{h}/{n}" if n else "-"))
            t.setItem(i, 6, _item(a["pending"]))
        rows = self.P.recent_predictions(150)
        t = self.acc_list
        t.setRowCount(len(rows))
        for i, (k, d, p, ts, conf, t1, inv, res, pe, mv) in enumerate(rows):
            t.setItem(i, 0, _item(self.M._dubai(ts)))
            t.setItem(i, 1, _item(self.P.info(k).get("name", k)))
            t.setItem(i, 2, _item(f"{d} {conf}%", GREEN if d == "UP" else RED if d == "DOWN" else GOLD))
            t.setItem(i, 3, _item(_f(p, p)))
            t.setItem(i, 4, _item(_f(t1, p)))
            t.setItem(i, 5, _item(_f(inv, p)))
            t.setItem(i, 6, _item(res or "waiting", GREEN if res == "HIT" else RED if res == "MISS" else GREY, True))
            t.setItem(i, 7, _item(f"{mv:+.2f}%" if mv is not None else "-"))

    # ------------------------------------------------------------------ correlation
    def _build_correlation(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.corr_days = QComboBox()
        self.corr_days.addItems(["30", "60", "120", "250"])
        self.corr_days.setCurrentText("60")
        b = QPushButton("Calculate")
        b.clicked.connect(self._calc_corr)
        row.addWidget(QLabel("Days"))
        row.addWidget(self.corr_days)
        row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(QLabel("+1 = always move together, -1 = always opposite, 0 = no link. Two trades on strongly "
                           "linked symbols (above +0.7) are almost the same trade - double risk."))
        self.corr_table = QTableWidget()
        self.corr_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.corr_table, 1)
        self.tabs.addTab(w, "🔗 Correlation")
        self._corr_result = None

    def _calc_corr(self):
        days = int(self.corr_days.currentText())
        self.corr_table.setRowCount(0)

        def work():
            try:
                self._corr_result = self.P.correlation(None, days)
            except Exception as e:
                self._corr_result = e
        threading.Thread(target=work, daemon=True).start()

    def _update_corr(self):
        c = self._corr_result
        if c is None:
            return
        self._corr_result = None
        if isinstance(c, Exception):
            QMessageBox.warning(self, "Correlation", str(c))
            return
        names = list(c.columns)
        t = self.corr_table
        t.setRowCount(len(names)); t.setColumnCount(len(names))
        t.setHorizontalHeaderLabels(names); t.setVerticalHeaderLabels(names)
        for i, a in enumerate(names):
            for j, b in enumerate(names):
                val = float(c.iloc[i, j])
                it = _item(f"{val:+.2f}", align=Qt.AlignCenter)
                strength = min(1.0, abs(val))
                base = QColor(48, 164, 108) if val >= 0 else QColor(229, 72, 77)
                base.setAlpha(int(40 + 180 * strength))
                it.setBackground(QBrush(base))
                t.setItem(i, j, it)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

    # ------------------------------------------------------------------ trading journal (MT5 history)
    def _build_journal(self):
        pg = self.pg
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.jr_days = QComboBox()
        self.jr_days.addItems(["7", "30", "90", "180", "365"])
        self.jr_days.setCurrentText("30")
        b = QPushButton("📒 Load my trades")
        b.clicked.connect(self._load_journal)
        ai = QPushButton("🧠 Coach me")
        ai.clicked.connect(lambda: self.ask_ai and self.ask_ai(
            f"Use trade_journal({self.jr_days.currentText()}) and coach me like a strict but kind trading mentor: "
            f"my 3 biggest mistakes with the money they cost, 3 rules I must follow from tomorrow, and which "
            f"symbols/hours I should stop trading."))
        for wd in (QLabel("Last days"), self.jr_days, b, ai):
            row.addWidget(wd)
        row.addStretch(1)
        v.addLayout(row)
        self.jr_kpi = QLabel("Reads your closed trades from MT5 (read-only). Open MT5 first.")
        self.jr_kpi.setTextFormat(Qt.RichText)
        self.jr_kpi.setWordWrap(True)
        v.addWidget(self.jr_kpi)
        split = QSplitter(Qt.Horizontal)
        self.jr_text = QTextBrowser()
        split.addWidget(self.jr_text)
        right = QSplitter(Qt.Vertical)
        self.jr_eq = pg.PlotWidget(title="Equity curve (closed trades)")
        self.jr_hours = pg.PlotWidget(title="Result by hour of the day (Dubai)")
        right.addWidget(self.jr_eq)
        right.addWidget(self.jr_hours)
        split.addWidget(right)
        split.setSizes([600, 700])
        v.addWidget(split, 1)
        self.tabs.addTab(w, "📒 Journal")
        self._jr_result = None

    def _load_journal(self):
        from tools import journal
        days = int(self.jr_days.currentText())
        self.jr_kpi.setText("reading MT5 history…")

        def work():
            try:
                self._jr_result = (days, journal.analyse(days))
            except Exception as e:
                self._jr_result = e
        threading.Thread(target=work, daemon=True).start()

    def _update_journal(self):
        r = self._jr_result
        if r is None:
            return
        self._jr_result = None
        if isinstance(r, Exception):
            self.jr_kpi.setText(f"<span style='color:{RED}'>{r}</span>")
            return
        from tools import journal
        days, a = r
        if not a["n"]:
            self.jr_kpi.setText(f"No closed trades in the last {days} days.")
            return
        col = GREEN if a["net"] >= 0 else RED
        pf = f"{a['profit_factor']:.2f}" if a["profit_factor"] else "-"
        self.jr_kpi.setText(f"<b>{a['n']}</b> trades · net <b style='color:{col}'>{a['net']:+.2f}</b> · win rate "
                            f"<b>{a['win_rate']:.0f}%</b> · profit factor <b>{pf}</b> · avg win {a['avg_win']:.2f} / "
                            f"avg loss {a['avg_loss']:.2f} · max drawdown {a['max_dd']:.2f}")
        esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;")
        txt = esc(journal.report_text(a, days)).replace("\n", "<br>")
        self.jr_text.setHtml(f"<div style='font-size:10.5pt'>{txt}</div>")
        self.jr_eq.clear()
        self.jr_eq.plot(list(range(1, len(a["equity"]) + 1)), a["equity"], pen=self.pg.mkPen(GOLD, width=2))
        self.jr_hours.clear()
        hours = sorted(a["by_hour"])
        vals = [a["by_hour"][h]["net"] for h in hours]
        self.jr_hours.addItem(self.pg.BarGraphItem(x=hours, height=vals, width=0.8,
                                                   brushes=[GREEN if x >= 0 else RED for x in vals]))

    # ------------------------------------------------------------------ backtest
    def _build_backtest(self):
        pg = self.pg
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.bt_sym = QComboBox()
        self._fill_symbol_combo(self.bt_sym)
        self.bt_days = QComboBox()
        self.bt_days.addItems(["90", "180", "365", "730"])
        self.bt_days.setCurrentText("365")
        self.bt_best = QCheckBox("only during best hours")
        b = QPushButton("🧪 Run backtest")
        b.clicked.connect(self._run_backtest)
        self.bt_wf_btn = QPushButton("🔬 Honest test (walk-forward)")
        self.bt_wf_btn.clicked.connect(self._run_walkforward)
        self.bt_prog_btn = QPushButton("🚀 Run as program")
        self.bt_prog_btn.setStyleSheet("background:#2d6cdf;color:#fff;font-weight:bold")
        self.bt_prog_btn.clicked.connect(self._run_backtest_program)
        for wd in (QLabel("Symbol"), self.bt_sym, QLabel("Days"), self.bt_days, self.bt_best, b, self.bt_wf_btn,
                   self.bt_prog_btn):
            row.addWidget(wd)
        row.addStretch(1)
        v.addLayout(row)
        self.bt_info = QLabel("Replays the Trade-plan rules on past prices (costs included, no news filter). "
                              "R = money risked per trade; with 1% risk +10R = +10%.")
        self.bt_info.setWordWrap(True)
        self.bt_info.setTextFormat(Qt.RichText)
        v.addWidget(self.bt_info)
        split = QSplitter(Qt.Vertical)
        self.bt_eq = pg.PlotWidget(title="Equity in R")
        split.addWidget(self.bt_eq)
        self.bt_table = _table(["Time (UTC)", "Direction", "Entry", "Stop-loss", "TP1", "TP2", "Result R", "Outcome"])
        split.addWidget(self.bt_table)
        v.addWidget(split, 1)
        self.tabs.addTab(w, "🧪 Backtest")
        self._bt_result = None

    def _run_backtest(self):
        from tools import backtest
        k, days, best = self.bt_sym.currentData(), int(self.bt_days.currentText()), self.bt_best.isChecked()
        self.bt_info.setText("running… (20-60 s)")

        def work():
            try:
                self._bt_result = backtest.run(k, days, 4, best)
            except Exception as e:
                self._bt_result = e
        threading.Thread(target=work, daemon=True).start()

    def _run_walkforward(self):
        from tools import backtest
        k, days, best = self.bt_sym.currentData(), int(self.bt_days.currentText()), self.bt_best.isChecked()
        self.bt_info.setText("running honest walk-forward test… (30-90 s)")

        def work():
            try:
                wf = backtest.walk_forward(k, days, 4, best)
                self._bt_wf = wf
                self._bt_result = wf["full"]
            except Exception as e:
                self._bt_result = e
        threading.Thread(target=work, daemon=True).start()

    def _run_backtest_program(self):
        """Run the honest backtest in its OWN separate window so the market app stays free."""
        from tools import agents
        k = self.bt_sym.currentData()
        args = {"symbol": k, "days": int(self.bt_days.currentText()), "best": self.bt_best.isChecked()}
        r = agents.launch_task("backtest", args)
        if r == "launched":
            self.bt_info.setText(f"<span style='color:{GREEN}'>Opened the honest test for {k} in its own window — "
                                 "this app stays free.</span>")
        else:
            self.bt_info.setText(f"<span style='color:{RED}'>Could not open it: {r}</span>")

    def _update_backtest(self):
        r = self._bt_result
        if r is None:
            return
        self._bt_result = None
        if isinstance(r, Exception):
            self.bt_info.setText(f"<span style='color:{RED}'>{r}</span>")
            return
        from tools import backtest
        self.bt_info.setText(backtest.text(r).replace("\n", "<br>"))
        wf = getattr(self, "_bt_wf", None)
        if wf:
            self._bt_wf = None
            self.bt_info.setText(backtest.wf_text(wf).replace("\n", "<br>"))
        self.bt_eq.clear()
        if r["n"]:
            self.bt_eq.plot(list(range(1, r["n"] + 1)), r["equity"], pen=self.pg.mkPen(GOLD, width=2))
        t = self.bt_table
        t.setRowCount(r["n"])
        for i, tr in enumerate(reversed(r["trades"])):
            p = tr["entry"]
            t.setItem(i, 0, _item(tr["time"].strftime("%Y-%m-%d %H:%M")))
            t.setItem(i, 1, _item("BUY" if tr["dir"] == "UP" else "SELL", GREEN if tr["dir"] == "UP" else RED))
            for j, kk in enumerate(("entry", "sl", "tp1", "tp2")):
                t.setItem(i, 2 + j, _item(_f(tr[kk], p)))
            t.setItem(i, 6, _item(f"{tr['R']:+.2f}", GREEN if tr["R"] > 0 else RED, True))
            t.setItem(i, 7, _item(tr["outcome"], GREY))

    # ------------------------------------------------------------------ trade plan (when + where)
    def _build_plan(self):
        pg = self.pg
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.plan_sym = QComboBox()
        self._fill_symbol_combo(self.plan_sym)
        self._fill_symbol_combo(self.bt_sym)
        self.plan_bal = QLineEdit()
        self.plan_bal.setPlaceholderText("balance (auto from MT5)")
        self.plan_bal.setFixedWidth(160)
        self.plan_risk = QComboBox()
        self.plan_risk.addItems(["0.5", "1", "1.5", "2"])
        self.plan_risk.setCurrentText("1")
        go = QPushButton("🧭 Make trade plan")
        go.clicked.connect(self._make_plan)
        chart = QPushButton("📈 Show on chart")
        chart.clicked.connect(lambda: self.plan and self.show_chart(self.plan["key"]))
        ai = QPushButton("🧠 AI: check this plan")
        ai.clicked.connect(lambda: self.ask_ai and self.ask_ai(
            f"Use market_trade_plan('{self.plan_sym.currentData()}') and market_news('{self.plan_sym.currentData()}', 12). "
            f"Check the plan like a careful senior trader: is the timing good, do the news agree, is the stop-loss in a "
            f"sensible place? Then tell me clearly: BUY, SELL or WAIT, at which price, stop-loss, take-profit, lot size "
            f"for risk {self.plan_risk.currentText()}%, and at what Dubai time."))
        for wd in (QLabel("Symbol"), self.plan_sym, QLabel("Balance"), self.plan_bal, QLabel("Risk %"),
                   self.plan_risk, go, chart, ai):
            row.addWidget(wd)
        row.addStretch(1)
        v.addLayout(row)
        split = QSplitter(Qt.Vertical)
        self.plan_text = QTextBrowser()
        self.plan_text.setOpenExternalLinks(False)
        self.plan_text.setHtml("<p style='color:#9aa3b8'>Choose a symbol and press <b>Make trade plan</b>. "
                               "SuperAI tells you <b>when</b> (best Dubai hours, news to avoid, is now good?) and "
                               "<b>where</b> to buy or sell (entry, stop-loss, take-profit 1 & 2, lot size).<br><br>"
                               "You place the order yourself in MT5 - SuperAI never trades.</p>")
        split.addWidget(self.plan_text)
        self.hour_plot = pg.PlotWidget()
        self.hour_plot.setMaximumHeight(230)
        self.hour_plot.setTitle("Average move per hour (Dubai time, last 60 days) - green = best hours, grey = quiet, "
                                "gold line = now")
        self.hour_plot.getAxis("bottom").setTicks([[(h, f"{h:02d}") for h in range(24)]])
        split.addWidget(self.hour_plot)
        split.setSizes([520, 230])
        v.addWidget(split, 1)
        self.tabs.addTab(w, "🧭 Trade plan")
        self.plan = None
        self._plan_result = None

    def show_plan(self, key):
        i = self.plan_sym.findData(key)
        if i >= 0:
            self.plan_sym.setCurrentIndex(i)
        self.tabs.setCurrentIndex(self.tabs.count() - 1)
        self._make_plan()

    def _make_plan(self):
        key = self.plan_sym.currentData()
        if not key:
            return
        try:
            bal = float(self.plan_bal.text().replace(",", "")) if self.plan_bal.text().strip() else None
        except ValueError:
            bal = None
        if bal:
            from core.config import config
            config.set("account_balance", bal)
        risk = float(self.plan_risk.currentText())
        self.plan_text.setHtml("<p>building the plan… (reads 4 timeframes, news, calendar and 60 days of hours)</p>")

        def work():
            try:
                self._plan_result = self.P.trade_plan(key, bal, risk)
            except Exception as e:
                self._plan_result = e
        threading.Thread(target=work, daemon=True).start()

    def _update_plan(self):
        p = self._plan_result
        if p is None:
            return
        self._plan_result = None
        if isinstance(p, Exception):
            self.plan_text.setHtml(f"<p style='color:{RED}'>Could not build the plan: {p}</p>")
            return
        self.plan = p
        if p.get("balance") and not self.plan_bal.text().strip():
            self.plan_bal.setText(f"{p['balance']:.0f}")
        price = p["price"]
        f = lambda x: _f(x, price)
        o = p["outlook"]
        vcol = {"READY": GREEN, "CAREFUL": GOLD, "WAIT": GOLD, "NO TRADE": RED}[p["verdict"]]
        vtxt = {"READY": "🟢 READY - setup and timing are OK", "CAREFUL": "🟡 CAREFUL - read the warnings",
                "WAIT": "⏳ WAIT - not the right moment", "NO TRADE": "⛔ NO TRADE - no clear opportunity"}[p["verdict"]]
        tcol = {"GOOD": GREEN, "OK": GOLD, "WAIT": RED, "CLOSED": RED}.get(p["time_verdict"], GREY)
        h = [f"<h2 style='margin:0'>{p['name']} &nbsp; {f(price)} &nbsp; <span style='color:{vcol}'>{vtxt}</span></h2>",
             f"<p>Outlook 24h: <b>{o['direction']} {o['confidence']}%</b> &nbsp; <small style='color:{GREY}'>"
             + " | ".join(o["reasons"]) + "</small></p>",
             f"<h3>⏰ When</h3><p>Now: <b style='color:{tcol}'>{p['time_verdict']}</b> - {p['time_reason']}</p>"]
        bt = p.get("best_times")
        if bt:
            h.append("<p>Best hours (Dubai, Mon-Fri): <b>" + "</b>, <b>".join(
                f"{s:02d}:00-{e:02d}:00" for s, e, _ in bt["windows"][:4]) + "</b> &nbsp; <small style='color:"
                f"{GREY}'>quiet: " + ", ".join(f"{q:02d}:00" for q in sorted(bt["quiet"])) + "</small></p>")
            if bt["events"]:
                h.append(f"<p style='color:{RED}'>⚠ Don't open trades 30 min before/after: " + "; ".join(
                    f"{self.M._dubai(t)} {c} {ti}" for ti, c, t, *_ in bt["events"][:5]) + "</p>")
        h.append("<h3>📍 Where</h3>")
        if not p["setups"]:
            h.append("<p>No setup now. Waiting is also a position.</p>")
        for s in p["setups"]:
            scol = GREEN if s["side"] == "BUY" else RED
            h.append(
                f"<table cellpadding='4' style='margin-bottom:10px;border:1px solid #2a2f3d'>"
                f"<tr><td colspan='2'><b>{s['label']}</b></td></tr>"
                f"<tr><td>Order</td><td><b style='color:{scol};font-size:13pt'>{s['order']}</b> at <b>{f(s['entry'])}</b>"
                f" <small>(zone {f(s['zone'][0])} - {f(s['zone'][1])})</small></td></tr>"
                f"<tr><td>Stop-loss</td><td><b style='color:{RED}'>{f(s['sl'])}</b></td></tr>"
                f"<tr><td>Take-profit 1</td><td><b style='color:{GREEN}'>{f(s['tp1'])}</b> - close half here and move "
                f"the stop-loss to the entry price</td></tr>"
                f"<tr><td>Take-profit 2</td><td><b style='color:{GREEN}'>{f(s['tp2'])}</b></td></tr>"
                f"<tr><td>Reward : risk</td><td>{s['rr']} : 1</td></tr>"
                f"<tr><td>Lot size</td><td><b>{s['lots'] if s['lots'] else '-'}</b> <small>{s['lots_note']}</small></td></tr>"
                f"</table>")
        for wtxt in p["warnings"]:
            h.append(f"<p style='color:{GOLD}'>⚠ {wtxt}</p>")
        h.append(f"<p><small style='color:{GREY}'>Rules-based plan from trend, levels, ATR, news and calendar - "
                 f"probabilities, not a promise. Most retail traders lose money: always use the stop-loss, risk max "
                 f"1-2%. You place the order yourself; SuperAI never trades.</small></p>")
        self.plan_text.setHtml("".join(h))
        # hours chart
        self.hour_plot.clear()
        if bt:
            prof = bt["profile"]
            good = {hh for s, e, _ in bt["windows"] for hh in (range(s, e) if s < e else list(range(s, 24)) + list(range(0, e)))}
            hours = [int(x) for x in prof.index]
            brushes = [GREEN if hh in good else "#3a3f4d" if hh in bt["quiet"] else "#5b6478" for hh in hours]
            self.hour_plot.addItem(self.pg.BarGraphItem(x=hours, height=list(prof.values), width=0.8, brushes=brushes))
            now_h = dt.datetime.now(self.M.TZ).hour + dt.datetime.now(self.M.TZ).minute / 60
            self.hour_plot.addLine(x=now_h, pen=self.pg.mkPen(GOLD, width=2))
            for ti, c, t, *_ in bt["events"]:
                eh = dt.datetime.fromtimestamp(t, self.M.TZ)
                self.hour_plot.addLine(x=eh.hour + eh.minute / 60, pen=self.pg.mkPen(RED, style=Qt.DashLine))
        self._draw_chart(force=True)

    # ------------------------------------------------------------------ watchlist
    def add_symbol(self):
        dlg = AddSymbolDialog(self)
        if dlg.exec():
            k, name, mt5, yf, kw = dlg.values()
            if not k:
                return
            self.P.add_symbol(k, name, mt5, yf, kw)
            self._watchlist_changed()

    def remove_symbol(self, key):
        if QMessageBox.question(self, "Watchlist", f"Remove {key} from the watchlist?") == QMessageBox.Yes:
            self.P.remove_symbol(key)
            self._watchlist_changed()

    def _watchlist_changed(self):
        self._fill_dashboard()
        self._fill_symbol_combo(self.chart_sym)
        self._fill_symbol_combo(self.al_sym)
        self._fill_symbol_combo(self.plan_sym)
        self._fill_symbol_combo(self.bt_sym)
        cur = self.news_sym.currentData()
        self.news_sym.blockSignals(True)
        self.news_sym.clear()
        self.news_sym.addItem("All news", "")
        for k in self.P.watchlist():
            self.news_sym.addItem(self.P.info(k).get("name", k), k)
        i = self.news_sym.findData(cur)
        self.news_sym.setCurrentIndex(max(0, i))
        self.news_sym.blockSignals(False)
        self.poller.force_analysis = True

    # ------------------------------------------------------------------ timers
    def _update_sessions(self):
        try:
            parts = []
            for n, op, txt in self.P.sessions_now():
                col = GREEN if op else GREY
                parts.append(f"<span style='color:{col}'>{'●' if op else '○'} {n}</span> <small>{txt}</small>")
            nxt = [e for e in self.poller.events if e[3] == "High" and e[2] > time.time()][:1]
            tail = ""
            if nxt:
                e = nxt[0]
                mins = int((e[2] - time.time()) / 60)
                col = RED if mins < 30 else GOLD
                tail = (f" &nbsp;|&nbsp; next HIGH impact: <b style='color:{col}'>{e[1]} {e[0]}</b> "
                        f"in {mins // 60}h{mins % 60:02d}m ({self.M._dubai(e[2])})")
            self.sessions.setText(f"Dubai {dt.datetime.now(self.M.TZ):%a %H:%M:%S} &nbsp; " + " &nbsp; ".join(parts) + tail)
        except Exception:
            pass

    def refresh(self):
        self._update_live()
        self._update_dashboard()
        self._update_sessions()
        if self.tabs.currentIndex() == 1:
            if self.poller.chart_req is None:
                self._chart_request()
            self._draw_chart()
        self._update_corr()
        self._update_plan()
        self._update_journal()
        self._update_backtest()

    def refresh_slow(self):
        i = self.tabs.currentIndex()
        try:
            if i == 2:
                self._update_news()
                self._update_sources()
            elif i == 3:
                self._update_calendar()
            elif i == 4:
                self._update_alerts()
                if not self.al_level.text():
                    self._prefill_alert()
            elif i == 5:
                self._update_accuracy()
        except Exception as e:
            self.status.setText(f"<span style='color:{RED}'>{e}</span>")

    # ------------------------------------------------------------------ live updates while Markets is open
    def showEvent(self, e):
        super().showEvent(e)
        from core.config import config
        if not self.poller.is_alive():                 # window was closed before -> start live prices again
            self.poller = _Poller()
            self.poller.start()
            self._chart_ver = -1
        if not self.timer.isActive():
            self.timer.start(1000)
        if not self.slow_timer.isActive():
            self.slow_timer.start(15000)
        self.poller.force_analysis = True
        self._open_pepperstone()
        mins = max(1, int(config.get("market_live_minutes", 2) or 2))
        self.live_timer.start(mins * 60000)
        if time.time() - self._live_last > 60:          # fresh update on every open (not twice in one minute)
            QTimer.singleShot(800, self._collect_now)

    def hideEvent(self, e):
        self.live_timer.stop()
        super().hideEvent(e)

    def _open_pepperstone(self, *_):
        def work():
            try:
                from tools import pepperstone
                status, text = pepperstone.open_if_needed()
            except Exception as ex:
                status, text = "error", f"Pepperstone: {ex}"
            color = {"open": GREEN, "started": GOLD, "off": GREY}.get(status, RED)
            icon = {"open": "🟢", "started": "⏳", "off": "⚪"}.get(status, "⚠️")
            self._pep_text = f"<span style='color:{color}'>{icon} {text}</span>"
            if status == "started":                     # show 'open' once MT5 is up
                time.sleep(25)
                try:
                    from tools import pepperstone
                    if pepperstone.is_running(pepperstone.find_terminal()):
                        self._pep_text = f"<span style='color:{GREEN}'>🟢 Pepperstone MT5 is open</span>"
                        self.poller.force_analysis = True
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def _collect_now(self):
        """Collect the latest market news (+ calendar every 15 min) in the background."""
        if self._collecting:
            return
        self._collecting = True
        self._live_result = ("busy", 0)

        def work():
            n, err = 0, None
            try:
                n = self.M.fetch_feeds()
                if time.time() - self._last_cal > 900:
                    self.M.fetch_calendar()
                    self._last_cal = time.time()
            except Exception as ex:
                err = str(ex)[:80]
            self._live_last = time.time()
            self.poller.last_db = 0                     # reload news / calendar tables now
            self.poller.force_analysis = True           # and re-run analysis + outlook
            self._live_result = ("error", err) if err else ("done", n)
            self._collecting = False
        threading.Thread(target=work, daemon=True).start()

    def _update_live(self):
        from core.config import config
        r = self._live_result
        if r is None:
            txt = ""
        elif r[0] == "busy":
            txt = f"<span style='color:{GOLD}'>📰 Collecting market update ...</span>"
        elif r[0] == "error":
            txt = f"<span style='color:{RED}'>📰 Update failed: {r[1]}</span>"
        else:
            mins = max(1, int(config.get("market_live_minutes", 2) or 2))
            when = dt.datetime.fromtimestamp(self._live_last).strftime("%H:%M")
            new = f"<b style='color:{GREEN}'>+{r[1]} new</b>" if r[1] else "no new headlines"
            txt = f"<span style='color:{GREY}'>📰 Updated {when} · {new} · every {mins} min</span>"
        full = "&nbsp;&nbsp;".join(x for x in (self._pep_text, txt) if x)
        if self.live.text() != full:
            self.live.setText(full)
            if r and r[0] == "done" and self.tabs.currentIndex() in (2, 3):
                QTimer.singleShot(3000, self.refresh_slow)   # News / Calendar tab shows the new items

    def closeEvent(self, e):
        self.poller.stop.set()
        self.timer.stop()
        self.slow_timer.stop()
        self.live_timer.stop()
        super().closeEvent(e)
