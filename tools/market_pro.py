"""
Market PRO - the "brain" part of the market tools (same logic as the SuperAI phone app, made stronger):

* Headline SENTIMENT per symbol (is this news good or bad for the price? EUR/USD falls when the dollar rises).
* 24h OUTLOOK per symbol: multi-timeframe trend (D1, H4, H1, M15) + RSI extremes + news sentiment + event risk
  -> UP / DOWN / RANGE with a probability (capped at 80% - markets are never certain), targets and the
  invalidation (stop) level.
* HONEST ACCURACY: every outlook is saved and graded automatically after 24 h from real prices
  (did it reach the target before the stop? where did the price end?), so you can see how often it is right.
* PRICE ALERTS: "tell me when gold goes above 2700" -> a message + sound in SuperAI.
* WATCHLIST: add any symbol (GBP/USD, USD/JPY, oil, Bitcoin, S&P 500, DXY ...).
* CORRELATION between your symbols (which ones move together / opposite).

READ-ONLY: nothing here can place, change or close a trade.
"""
import datetime as dt
import math
import os
import re
import sqlite3
import threading
import time

import numpy as np
import pandas as pd

from core.config import config, DATA_DIR
from core.runtime import runtime
from tools.registry import tool
from tools import market as M

# ------------------------------------------------------------------ watchlist + ready-made symbols
DEFAULT_WATCH = ["EURUSD", "GOLD", "SILVER", "WHEAT"]

PRESETS = {
    "GBPUSD": {"mt5": ["GBPUSD"], "yf": "GBPUSD=X", "name": "GBP/USD", "ccy": ["USD", "GBP"],
               "kw": ["pound", "sterling", "gbp", "boe", "bank of england", "uk ", "britain", "dollar", "fed"]},
    "USDJPY": {"mt5": ["USDJPY"], "yf": "JPY=X", "name": "USD/JPY", "ccy": ["USD", "JPY"],
               "kw": ["yen", "jpy", "boj", "bank of japan", "japan", "dollar", "fed", "yields"]},
    "AUDUSD": {"mt5": ["AUDUSD"], "yf": "AUDUSD=X", "name": "AUD/USD", "ccy": ["USD", "AUD", "CNY"],
               "kw": ["aussie", "aud", "rba", "australia", "china", "iron ore", "dollar"]},
    "USDCAD": {"mt5": ["USDCAD"], "yf": "CAD=X", "name": "USD/CAD", "ccy": ["USD", "CAD"],
               "kw": ["loonie", "cad", "boc", "canada", "oil", "crude", "dollar"]},
    "OIL": {"mt5": ["XTIUSD", "USOIL", "WTI", "SpotCrude", "CL"], "yf": "CL=F", "name": "Oil (WTI)", "ccy": ["USD"],
            "kw": ["oil", "crude", "wti", "brent", "opec", "barrel", "energy", "inventories", "eia"]},
    "BTC": {"mt5": ["BTCUSD", "BITCOIN"], "yf": "BTC-USD", "name": "Bitcoin", "ccy": ["USD"],
            "kw": ["bitcoin", "btc", "crypto", "etf", "sec ", "stablecoin"]},
    "US500": {"mt5": ["US500", "SPX500", "SP500", "US500.cash"], "yf": "^GSPC", "name": "S&P 500", "ccy": ["USD"],
              "kw": ["s&p", "stocks", "wall street", "equities", "nasdaq", "dow", "earnings"]},
    "DXY": {"mt5": ["USDX", "DXY", "DOLLARINDEX"], "yf": "DX-Y.NYB", "name": "US Dollar Index", "ccy": ["USD"],
            "kw": ["dollar", "greenback", "dxy", "usd", "fed", "powell", "yields", "treasury"]},
}

EXTRA_FEEDS = [
    ["FXEmpire", "https://www.fxempire.com/api/v1/en/articles/rss/news"],
    ["DailyForex", "https://www.dailyforex.com/rss/forexnews.xml"],
    ["Yahoo Finance", "https://finance.yahoo.com/news/rssindex"],
    ["Nasdaq Commodities", "https://www.nasdaq.com/feed/rssoutbound?category=Commodities"],
]


def watchlist():
    w = config.get("market_watchlist") or DEFAULT_WATCH
    return [M._key(x) for x in w]


def add_symbol(key, name="", mt5_names="", yahoo="", keywords="", currencies="USD"):
    key = M._key(key)
    syms = dict(config.get("market_symbols") or {})
    if key in PRESETS and not (mt5_names or yahoo):
        syms[key] = PRESETS[key]
    elif key not in M.DEFAULT_SYMBOLS:
        syms[key] = {"mt5": [x.strip() for x in (mt5_names or key).split(",") if x.strip()],
                     "yf": yahoo.strip() or key, "name": name.strip() or key,
                     "ccy": [x.strip().upper() for x in (currencies or "USD").split(",") if x.strip()],
                     "kw": [x.strip().lower() for x in (keywords or name or key).split(",") if x.strip()]}
    config.set("market_symbols", syms)
    w = watchlist()
    if key not in w:
        w.append(key)
        config.set("market_watchlist", w)
    M._mt5_state["names"].pop(key, None)
    return key


def remove_symbol(key):
    key = M._key(key)
    w = [x for x in watchlist() if x != key]
    config.set("market_watchlist", w or DEFAULT_WATCH)


def info(key):
    return M.symbols().get(M._key(key), {"name": key, "kw": [key.lower()], "ccy": ["USD"]})


# ------------------------------------------------------------------ headline sentiment
UP_WORDS = ["rise", "rises", "rising", "rose", "gain", "gains", "jump", "jumps", "surge", "surges", "rally",
            "rallies", "climb", "climbs", "higher", "record high", "all-time high", "soar", "soars", "rebound",
            "strong", "stronger", "bullish", "advance", "advances", "up ", "boost", "tops", "spikes", "firmer"]
DOWN_WORDS = ["fall", "falls", "falling", "fell", "drop", "drops", "slide", "slides", "slump", "plunge", "plunges",
              "decline", "declines", "lower", "weak", "weaker", "bearish", "tumble", "tumbles", "retreat",
              "sink", "sinks", "down ", "losses", "slips", "dips", "sell-off", "selloff", "softer", "eases"]
# words that make the dollar stronger even without "dollar rises"
USD_UP = ["hawkish", "rate hike", "hot inflation", "strong jobs", "beats expectations", "higher yields"]
USD_DOWN = ["dovish", "rate cut", "cooling inflation", "weak jobs", "misses expectations", "lower yields"]
SAFE_HAVEN = ["war", "attack", "missile", "conflict", "crisis", "tensions", "escalat", "sanction", "recession"]


def _dir(t):
    return sum(w in t for w in UP_WORDS) - sum(w in t for w in DOWN_WORDS)


def headline_score(key, title):
    """+1 = good for this symbol's price, -1 = bad, 0 = neutral/unclear."""
    key = M._key(key)
    t = " " + (title or "").lower() + " "
    # "New Zealand dollar", "Australian dollar" ... are NOT the US dollar
    t = re.sub(r"(new zealand|kiwi|australian|aussie|canadian|singapore|hong kong|taiwan)\s+dollar", r"\1 nzd", t)
    d = max(-1, min(1, _dir(t)))
    has = lambda words: any(w in t for w in words)
    us_context = has(["fed ", "fed's", "fomc", "powell", "u.s.", " us ", "dollar", "usd", "treasury", "america",
                      "payroll", "nfp", "white house", "tariff"])
    usd = ((1 if has(USD_UP) else 0) - (1 if has(USD_DOWN) else 0)) if us_context else 0
    usd_named = has(["dollar", "usd", "greenback", "treasury yield", "dxy"]) or (has(["yields"]) and us_context)
    if key in ("EURUSD", "GBPUSD", "AUDUSD"):
        base = {"EURUSD": ["euro", "eur/usd", "eurusd", "ecb", "eur "], "GBPUSD": ["pound", "sterling", "gbp", "boe"],
                "AUDUSD": ["aussie", "aud", "rba"]}[key]
        if has(base) and d:
            return d
        if usd_named and d:
            return -d
        return -usd
    if key in ("USDJPY", "USDCAD", "DXY"):
        if usd_named and d:
            return d
        return usd
    if key in ("GOLD", "SILVER"):
        metal = ["gold", "xau", "bullion"] if key == "GOLD" else ["silver", "xag"]
        if has(metal + ["precious"]) and d:
            return d
        if usd_named and d:
            return -d
        if usd:
            return -usd
        return 1 if has(SAFE_HAVEN) else 0
    kw = info(key).get("kw", [])[:4]
    return d if (kw and has(kw)) else 0


def news_sentiment(key, hours=12, limit=25):
    """(score -3..+3, [(time, source, title, +1/0/-1, link)])"""
    key = M._key(key)
    kw = info(key).get("kw") or [key.lower()]
    rows = M._news(kw, hours, 120)
    rows = sorted(rows, key=lambda r: (-r[4], -r[0]))[:limit]
    rows.sort(key=lambda r: -r[0])
    out = [(p, s, t, headline_score(key, t), l) for p, s, t, l, _ in rows]
    raw = sum(x[3] for x in out)
    return max(-3, min(3, raw)), out


# ------------------------------------------------------------------ 24 h outlook
def event_risk(key, hours=6):
    """High-impact events for this symbol's currencies in the next N hours."""
    try:
        return M._events(0, hours, ("High",), info(key).get("ccy", ["USD"]))
    except Exception:
        return []


def outlook(key, a=None):
    """Rule-based 24h outlook. Returns dict or raises."""
    key = M._key(key)
    a = a or M.analyse(key)
    price = a["price"]
    tf = a["tf"]
    sc = lambda t: tf.get(t, {}).get("score", 0)
    trend = sc("D1") * 2 + sc("H4") * 1.5 + sc("H1") + sc("M15") * 0.5          # -25 .. +25
    trend_pts = trend / 5                                                         # -5 .. +5
    rsi = tf.get("H1", {}).get("rsi", 50)
    rsi_pts = -2 if rsi > 75 else -1 if rsi > 68 else 2 if rsi < 25 else 1 if rsi < 32 else 0
    try:
        news, _ = news_sentiment(key, 12)
    except Exception:
        news = 0
    score = trend_pts + rsi_pts + news
    direction = "UP" if score >= 2.5 else "DOWN" if score <= -2.5 else "RANGE"
    events = event_risk(key, 6)
    conf = 50 + abs(score) * 5
    # timeframes agreeing = more confidence; big news soon = less confidence
    signs = [np.sign(sc(t)) for t in ("D1", "H4", "H1") if sc(t)]
    if signs and len(set(signs)) == 1:
        conf += 5
    if events:
        conf -= 10
    conf = int(max(35, min(80, conf)))
    atr = (a.get("ranges") or {}).get("atr") or tf.get("D1", {}).get("atr") or price * 0.005
    res = (a.get("res") or [None])[0]
    sup = (a.get("sup") or [None])[0]
    up1 = res if res and res - price < atr * 1.5 else price + atr * 0.6
    dn1 = sup if sup and price - sup < atr * 1.5 else price - atr * 0.6
    if direction == "UP":
        t1, t2, inv = up1, max(up1, price) + atr * 0.5, min(dn1, price - atr * 0.4)
    elif direction == "DOWN":
        t1, t2, inv = dn1, min(dn1, price) - atr * 0.5, max(up1, price + atr * 0.4)
    else:
        t1, t2, inv = up1, dn1, None
    reasons = [f"trend D1 {tf.get('D1', {}).get('trend', '-')}, H4 {tf.get('H4', {}).get('trend', '-')}, "
               f"H1 {tf.get('H1', {}).get('trend', '-')}",
               f"RSI(H1) {rsi:.0f}" + (" overbought" if rsi > 68 else " oversold" if rsi < 32 else ""),
               f"news sentiment {news:+d}"]
    if events:
        reasons.append("HIGH-IMPACT NEWS SOON: " + "; ".join(f"{M._dubai(e[2])} {e[1]} {e[0]}" for e in events[:3]))
    return {"key": key, "name": a["name"], "price": price, "direction": direction, "confidence": conf,
            "score": round(score, 1), "news": news, "target1": t1, "target2": t2, "invalidation": inv,
            "atr": atr, "events": events, "reasons": reasons, "time": time.time()}


def outlook_text(o):
    f = lambda x: M.fmt(x, o["price"]) if x is not None else "-"
    if o["direction"] == "RANGE":
        lvl = f"range {f(o['target2'])} - {f(o['target1'])} (break out of it = new move)"
    else:
        lvl = f"targets {f(o['target1'])} / {f(o['target2'])}, wrong if price reaches {f(o['invalidation'])}"
    acc = accuracy(o["key"])
    return (f"OUTLOOK 24h: {o['direction']} ({o['confidence']}%) - {lvl}\n    why: " + " | ".join(o["reasons"])
            + f"\n    past accuracy: {acc['text']}")


# ------------------------------------------------------------------ prediction log + automatic grading
_lock = threading.Lock()


def _db():
    con = sqlite3.connect(os.path.join(DATA_DIR, "market.db"), check_same_thread=False)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS predictions(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, direction TEXT,
        price REAL, time REAL, confidence INTEGER, target1 REAL, invalidation REAL, score REAL, target2 REAL,
        result TEXT DEFAULT '', end_price REAL, move_pct REAL);
    CREATE INDEX IF NOT EXISTS idx_pred_key ON predictions(key, time);
    CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, cond TEXT, level REAL,
        note TEXT, created REAL, triggered REAL, price_then REAL);
    """)
    try:
        con.execute("ALTER TABLE predictions ADD COLUMN target2 REAL")
    except sqlite3.OperationalError:
        pass
    return con


def log_outlook(o, every_hours=4):
    """Save the outlook (max one per symbol every few hours) so it can be graded later."""
    with _lock:
        con = _db()
        last = con.execute("SELECT MAX(time) FROM predictions WHERE key=?", (o["key"],)).fetchone()[0]
        if not last or time.time() - last > every_hours * 3600:
            con.execute("INSERT INTO predictions(key,direction,price,time,confidence,target1,invalidation,score,target2) "
                        "VALUES(?,?,?,?,?,?,?,?,?)", (o["key"], o["direction"], o["price"], o["time"], o["confidence"],
                                                      o["target1"], o["invalidation"], o["score"], o["target2"]))
            con.commit()
        con.close()


def grade(key=None):
    """Grade outlooks older than 24 h using real H1 prices. Returns number graded."""
    with _lock:
        con = _db()
        q = "SELECT id,key,direction,price,time,target1,invalidation,target2 FROM predictions WHERE result='' AND time<?"
        rows = con.execute(q + (" AND key=?" if key else ""),
                           (time.time() - 24 * 3600,) + ((M._key(key),) if key else ())).fetchall()
        con.close()
    if not rows:
        return 0
    bars = {}
    done = 0
    for pid, k, d, p0, t0, t1, inv, t2 in rows:
        try:
            if k not in bars:
                bars[k] = M.get_bars(k, "H1", 24 * 40)[0]
            df = bars[k]
            start, end = pd.Timestamp(t0, unit="s", tz="UTC"), pd.Timestamp(t0 + 24 * 3600, unit="s", tz="UTC")
            win = df[(df.index > start) & (df.index <= end)]
            if len(win) < 3:
                if time.time() - t0 > 10 * 86400:       # no data for that period (weekend / too old)
                    _save_grade(pid, "SKIP", p0, 0)
                continue
            p_end = float(win["close"].iloc[-1])
            move = (p_end / p0 - 1) * 100
            res = None
            if d in ("UP", "DOWN") and t1 and inv:
                for _, b in win.iterrows():               # which came first: target or stop?
                    hit_t = b.high >= t1 if d == "UP" else b.low <= t1
                    hit_s = b.low <= inv if d == "UP" else b.high >= inv
                    if hit_s and not hit_t:
                        res = "MISS"
                        break
                    if hit_t:
                        res = "HIT"
                        break
                if res is None:
                    res = "HIT" if (move > 0.05 if d == "UP" else move < -0.05) else "MISS"
            else:                                         # RANGE: right if it ended inside the expected band
                top, bot = max(t1 or p0, t2 or p0), min(t1 or p0, t2 or p0)
                pad = (top - bot) * 0.25 or p0 * 0.002
                res = "HIT" if bot - pad <= p_end <= top + pad else "MISS"
            _save_grade(pid, res, p_end, move)
            done += 1
        except Exception as e:
            runtime.emit("error", f"grading {k}: {e}")
    return done


def _save_grade(pid, res, p_end, move):
    with _lock:
        con = _db()
        con.execute("UPDATE predictions SET result=?, end_price=?, move_pct=? WHERE id=?", (res, p_end, move, pid))
        con.commit()
        con.close()


def accuracy(key=None):
    with _lock:
        con = _db()
        rows = con.execute("SELECT key,direction,result,confidence FROM predictions WHERE result IN ('HIT','MISS')"
                           + (" AND key=?" if key else ""), ((M._key(key),) if key else ())).fetchall()
        pending = con.execute("SELECT COUNT(*) FROM predictions WHERE result=''" + (" AND key=?" if key else ""),
                              ((M._key(key),) if key else ())).fetchone()[0]
        con.close()
    hits = sum(r[2] == "HIT" for r in rows)
    n = len(rows)
    by_dir = {}
    for _, d, r, _c in rows:
        h, t = by_dir.get(d, (0, 0))
        by_dir[d] = (h + (r == "HIT"), t + 1)
    text = (f"{hits}/{n} correct ({hits / n * 100:.0f}%)" if n else "measuring (first result 24 h after the first outlook)")
    if pending:
        text += f", {pending} waiting"
    return {"hits": hits, "total": n, "pct": hits / n * 100 if n else None, "by_dir": by_dir, "pending": pending,
            "text": text}


def recent_predictions(limit=60):
    with _lock:
        con = _db()
        rows = con.execute("SELECT key,direction,price,time,confidence,target1,invalidation,result,end_price,move_pct "
                           "FROM predictions ORDER BY time DESC LIMIT ?", (limit,)).fetchall()
        con.close()
    return rows


# ------------------------------------------------------------------ price alerts
def add_alert(symbol, level, cond="auto", note=""):
    key = M._key(symbol)
    level = float(level)
    price = M.get_tick(key)["last"]
    if cond not in ("above", "below"):
        cond = "above" if level > price else "below"
    with _lock:
        con = _db()
        cur = con.execute("INSERT INTO alerts(key,cond,level,note,created) VALUES(?,?,?,?,?)",
                          (key, cond, level, note or "", time.time()))
        con.commit()
        aid = cur.lastrowid
        con.close()
    return aid, cond, price


def alerts(active_only=True):
    with _lock:
        con = _db()
        rows = con.execute("SELECT id,key,cond,level,note,created,triggered,price_then FROM alerts"
                           + (" WHERE triggered IS NULL" if active_only else "") + " ORDER BY id DESC").fetchall()
        con.close()
    return rows


def delete_alert(aid):
    with _lock:
        con = _db()
        n = con.execute("DELETE FROM alerts WHERE id=?", (int(aid),)).rowcount
        con.commit()
        con.close()
    return n


def check_alerts(prices):
    """prices: {key: price}. Fires and marks alerts that crossed their level."""
    fired = []
    for aid, key, cond, level, note, created, trig, _ in alerts(True):
        p = prices.get(key)
        if p is None:
            continue
        if (cond == "above" and p >= level) or (cond == "below" and p <= level):
            with _lock:
                con = _db()
                con.execute("UPDATE alerts SET triggered=?, price_then=? WHERE id=?", (time.time(), p, aid))
                con.commit()
                con.close()
            msg = (f"⚠️🔔 PRICE ALERT: {info(key).get('name', key)} is {cond} {M.fmt(level, p)} "
                   f"(now {M.fmt(p, p)})" + (f" - {note}" if note else ""))
            fired.append(msg)
            runtime.emit("market", msg)
            _beep()
            _phone(msg)
    return fired


def _phone(msg):
    try:
        from tools import notify
        notify.send(msg)
    except Exception:
        pass


def _beep():
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        pass


class ProWatcher(threading.Thread):
    """Checks price alerts every few seconds; makes + grades outlooks every 30 min."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.prices = {}
        self.last_outlook = 0
        self.last_verdict = {}

    def run(self):
        while not self.stop.is_set():
            try:
                keys = {a[1] for a in alerts(True)}
                for k in keys:
                    try:
                        self.prices[k] = M.get_tick(k)["last"]
                    except Exception:
                        pass
                if keys:
                    check_alerts(self.prices)
                if time.time() - self.last_outlook > 1800:
                    self.last_outlook = time.time()
                    for k in watchlist():
                        try:
                            a = M.analyse(k)
                            log_outlook(outlook(k, a))
                            p = trade_plan(k, a=a)
                            if p["verdict"] == "READY" and self.last_verdict.get(k) != "READY" and p["setups"]:
                                s = p["setups"][0]
                                f = lambda x: M.fmt(x, p["price"])
                                msg = (f"⚠️🧭 TRADE PLAN READY: {p['name']} {f(p['price'])} - {s['order']} at "
                                       f"{f(s['entry'])}, stop-loss {f(s['sl'])}, TP1 {f(s['tp1'])}, TP2 {f(s['tp2'])}"
                                       f" (outlook {p['outlook']['direction']} {p['outlook']['confidence']}%). "
                                       f"Check it yourself before you trade.")
                                runtime.emit("market", msg)
                                _phone(msg)
                            self.last_verdict[k] = p["verdict"]
                        except Exception:
                            pass
                    grade()
            except Exception as e:
                runtime.emit("error", f"market pro watcher: {e}")
            live = M._mt5_state.get("ok")
            self.stop.wait(3 if live else 30)


pro_watcher = None


def start():
    global pro_watcher
    if pro_watcher is None or not pro_watcher.is_alive():
        pro_watcher = ProWatcher()
        pro_watcher.start()
    return pro_watcher


# ------------------------------------------------------------------ correlation, sessions
def correlation(keys=None, days=60):
    keys = [M._key(k) for k in (keys or watchlist())]
    closes = {}
    for k in keys:
        try:
            df = M.get_bars(k, "D1", days + 5)[0]
            closes[info(k).get("name", k)] = df["close"].tail(days)
        except Exception:
            pass
    if len(closes) < 2:
        return None
    frame = pd.DataFrame(closes)
    frame.index = frame.index.normalize()
    frame = frame.groupby(level=0).last()
    return frame.pct_change().dropna(how="all").corr()


def sessions_now():
    """[(name, open?, 'opens/closes in ...')] for Sydney, Tokyo, London, New York."""
    from zoneinfo import ZoneInfo
    out = []
    now = dt.datetime.now(dt.timezone.utc)
    for name, tz, a, b in (("Sydney", "Australia/Sydney", 7, 16), ("Tokyo", "Asia/Tokyo", 9, 18),
                           ("London", "Europe/London", 8, 17), ("New York", "America/New_York", 8, 17)):
        loc = now.astimezone(ZoneInfo(tz))
        weekday = loc.weekday() < 5
        open_ = weekday and a <= loc.hour < b
        if open_:
            mins = (b - loc.hour) * 60 - loc.minute
            out.append((name, True, f"closes in {mins // 60}h{mins % 60:02d}"))
        else:
            nxt = loc.replace(hour=a, minute=0, second=0, microsecond=0)
            if loc.hour >= a or not weekday:
                nxt += dt.timedelta(days=1)
            while nxt.weekday() >= 5:
                nxt += dt.timedelta(days=1)
            mins = int((nxt - loc).total_seconds() // 60)
            out.append((name, False, f"opens in {mins // 60}h{mins % 60:02d}"))
    return out


def snapshot(keys=None):
    """Compact live text of all symbols for the AI."""
    lines = []
    for k in keys or watchlist():
        try:
            a = M.analyse(k)
            o = outlook(k, a)
            lines.append(M.report(a) + "\n  " + outlook_text(o))
        except Exception as e:
            lines.append(f"■ {k}: error {e}")
    return "\n\n".join(lines)


# ------------------------------------------------------------------ AI tools
@tool("24-hour OUTLOOK / PREDICTION for symbols: direction UP/DOWN/RANGE with probability %, targets, the level "
      "that proves it wrong, the reasons (trend, RSI, news sentiment, upcoming events) and the measured past accuracy.",
      {"symbols": ("string", "Comma list, default = his watchlist (EURUSD,GOLD,SILVER,WHEAT)")})
def market_outlook(symbols=""):
    runtime.emit("status", "Building market outlook...")
    keys = [x.strip() for x in (symbols or "").split(",") if x.strip()] or watchlist()
    out = []
    for k in keys:
        runtime.check_stop()
        try:
            o = outlook(k)
            log_outlook(o)
            out.append(f"■ {o['name']}  {M.fmt(o['price'], o['price'])}\n  " + outlook_text(o))
        except Exception as e:
            out.append(f"■ {k}: error {e}")
    return ("System outlook (rules: trend D1/H4/H1/M15 + RSI + headline sentiment + event risk; confidence capped "
            "at 80%):\n\n" + "\n\n".join(out) + M.DISCLAIMER)


@tool("How accurate SuperAI's past market outlooks were (graded automatically 24 h later from real prices).",
      {"symbol": ("string", "optional symbol, empty = all")})
def outlook_accuracy(symbol=""):
    grade()
    lines = [f"Overall: {accuracy()['text']}"]
    for k in watchlist():
        a = accuracy(k)
        if a["total"] or a["pending"]:
            dirs = ", ".join(f"{d} {h}/{t}" for d, (h, t) in a["by_dir"].items())
            lines.append(f"- {info(k).get('name', k)}: {a['text']}" + (f" ({dirs})" if dirs else ""))
    if symbol:
        rows = [r for r in recent_predictions(200) if r[0] == M._key(symbol)][:15]
        for k, d, p, t, c, t1, inv, res, pe, mv in rows:
            lines.append(f"  {M._dubai(t)} {d} {c}% from {M.fmt(p, p)} -> {res or 'waiting'}"
                         + (f" (24h move {mv:+.2f}%)" if mv is not None else ""))
    return "\n".join(lines)


@tool("Set a PRICE ALERT: SuperAI shows a message and beeps when the price goes above/below the level.",
      {"symbol": ("string", "EURUSD / GOLD / SILVER / WHEAT / any watchlist symbol"),
       "level": ("number", "price level"),
       "condition": ("string", "above / below / auto (default: decided from current price)"),
       "note": ("string", "optional reminder text")}, required=["symbol", "level"])
def set_price_alert(symbol, level, condition="auto", note=""):
    aid, cond, price = add_alert(symbol, level, condition, note)
    start()
    return f"Alert #{aid} set: {info(symbol).get('name', symbol)} {cond} {level} (now {M.fmt(price, price)})."


@tool("List active price alerts (and recently triggered ones).")
def list_price_alerts():
    act = alerts(True)
    old = [a for a in alerts(False) if a[6]][:5]
    lines = [f"#{a[0]} {info(a[1]).get('name', a[1])} {a[2]} {a[3]} {a[4] or ''}" for a in act] or ["(no active alerts)"]
    if old:
        lines.append("Recently triggered:")
        lines += [f"#{a[0]} {a[1]} {a[2]} {a[3]} at {M._dubai(a[6])}" for a in old]
    return "\n".join(lines)


@tool("Delete a price alert by its number.", {"alert_id": ("integer", "alert number")})
def delete_price_alert(alert_id):
    return "Deleted." if delete_alert(alert_id) else "No alert with that number."


@tool("Correlation between symbols over the last N days (+1 move together, -1 move opposite).",
      {"symbols": ("string", "comma list, default watchlist"), "days": ("integer", "default 60")})
def market_correlation(symbols="", days=60):
    keys = [x.strip() for x in (symbols or "").split(",") if x.strip()] or None
    c = correlation(keys, int(days or 60))
    if c is None:
        return "Not enough price data."
    return f"Daily-return correlation, last {days} days:\n" + c.round(2).to_string()


@tool("Add a symbol to his market watchlist (ready-made: GBPUSD, USDJPY, AUDUSD, USDCAD, OIL, BTC, US500, DXY; "
      "or any MT5 symbol with its Yahoo ticker).",
      {"symbol": ("string", "short name e.g. OIL or GBPUSD"), "name": ("string", "display name"),
       "mt5_names": ("string", "MT5 symbol name(s), comma list"), "yahoo": ("string", "Yahoo ticker e.g. CL=F"),
       "keywords": ("string", "news keywords, comma list")}, required=["symbol"])
def add_watch_symbol(symbol, name="", mt5_names="", yahoo="", keywords=""):
    k = add_symbol(symbol, name, mt5_names, yahoo, keywords)
    return f"{k} added. Watchlist now: {', '.join(watchlist())}"


@tool("Live market snapshot of ALL watchlist symbols in one go: price, trend, levels, ranges and 24h outlook.")
def market_snapshot():
    return snapshot() + M.DISCLAIMER


@tool("Market sessions now (Sydney/Tokyo/London/New York open or closed, Dubai time) and the next high-impact events.")
def market_sessions():
    lines = [f"Dubai time now: {dt.datetime.now(M.TZ):%a %d %b %H:%M}"]
    for n, op, txt in sessions_now():
        lines.append(f"- {n}: {'OPEN' if op else 'closed'} ({txt})")
    ev = M._events(0, 24, ("High",))[:8]
    if ev:
        lines.append("Next high-impact events: " + "; ".join(f"{M._dubai(t)} {c} {ti}" for ti, c, t, *_ in ev))
    return "\n".join(lines)


# ================================================================== TRADE PLAN: when + where to buy / sell
_bt_cache = {}


def best_times(key, days=60):
    """Which Dubai hours this symbol really moves (from its own history) + today's news to avoid."""
    key = M._key(key)
    c = _bt_cache.get(key)
    if c and time.time() - c[0] < 6 * 3600:
        prof = c[1]
    else:
        prof = None
    if prof is not None:
        return _bt_from_profile(key, prof)
    df = M.get_bars(key, "H1", days * 24)[0]
    loc = df.copy()
    loc.index = loc.index.tz_convert(M.TZ)
    loc["rng"] = (loc["high"] - loc["low"]) / loc["close"] * 100
    loc = loc[loc.index.dayofweek < 5]
    prof = loc.groupby(loc.index.hour)["rng"].mean()
    _bt_cache[key] = (time.time(), prof)
    return _bt_from_profile(key, prof)


def _bt_from_profile(key, prof):
    thr = prof.quantile(0.65)
    good = sorted(int(h) for h, v in prof.items() if v >= thr)
    windows = []                               # merge neighbouring good hours: [(start_h, end_h, avg_move%)]
    for h in good:
        if windows and windows[-1][1] == h:
            s, _, vals = windows[-1]
            windows[-1] = (s, h + 1, vals + [prof[h]])
        else:
            windows.append((h, h + 1, [prof[h]]))
    windows = [(s, e % 24, float(np.mean(v))) for s, e, v in windows]
    windows.sort(key=lambda w: -w[2])
    quiet = [int(h) for h in prof.nsmallest(4).index]
    events = M._events(0, 24, ("High",), info(key).get("ccy", ["USD"]))
    return {"profile": prof, "windows": windows, "quiet": quiet, "events": events, "avg": float(prof.mean())}


def timing_verdict(key, bt, o=None):
    """Is NOW a good time? -> (GOOD / OK / WAIT / CLOSED, reason)"""
    now = dt.datetime.now(M.TZ)
    if now.weekday() >= 5 or (now.weekday() == 0 and now.hour < 2):
        return "CLOSED", "weekend - market closed (opens Monday ~02:00 Dubai)"
    for title, ccy, t, *_ in bt["events"]:
        mins = (t - time.time()) / 60
        if -20 < mins < 90:
            when = f"in {int(mins)} min" if mins > 0 else f"{int(-mins)} min ago"
            return "WAIT", (f"high-impact news {ccy} {title} {when} - wait until ~30 min after it "
                            f"({M._dubai(t + 1800)}) so the spike settles")
    h = now.hour
    in_window = any((s <= h < e) if s < e else (h >= s or h < e) for s, e, _ in bt["windows"])
    if h in bt["quiet"]:
        return "WAIT", "quiet hour for this symbol - small moves, spreads can be wide"
    if in_window:
        return "GOOD", "one of the most active hours for this symbol"
    return "OK", "normal activity - better inside the best windows"


def _lot_size(key, entry, sl, balance, risk_pct):
    """Lots so that hitting the stop-loss loses risk_pct % of the balance. (None, reason) if unknown."""
    if not balance or not entry or not sl or entry == sl:
        return None, "enter your balance to get the lot size"
    risk_money = balance * risk_pct / 100
    mt5 = M._mt5()
    name = M._mt5_name(key) if mt5 else None
    step, vmin, per_unit = 0.01, 0.01, None
    if name:
        si = mt5.symbol_info(name)
        if si and si.trade_tick_size:
            per_unit = si.trade_tick_value / si.trade_tick_size       # account money per 1.0 price move per lot
            step, vmin = si.volume_step or 0.01, si.volume_min or 0.01
    else:
        per_unit = {"EURUSD": 100000, "GBPUSD": 100000, "AUDUSD": 100000, "GOLD": 100, "SILVER": 5000}.get(key)
    if not per_unit:
        return None, "lot size unknown for this symbol without MT5 - use position_size_calculator"
    lots = risk_money / (abs(entry - sl) * per_unit)
    lots = math.floor(lots / step + 1e-9) * step
    if lots < vmin:
        return vmin, f"even the smallest lot ({vmin}) risks more than {risk_pct}% - skip this trade"
    return round(lots, 2), f"loses {risk_money:.0f} ({risk_pct:g}% of {balance:.0f}) if the stop-loss is hit"


def account_balance():
    """Balance from MT5 (read-only) or config 'account_balance'."""
    try:
        mt5 = M._mt5()
        if mt5:
            ai = mt5.account_info()
            if ai and ai.balance:
                return float(ai.balance), ai.currency
    except Exception:
        pass
    b = config.get("account_balance")
    return (float(b), "USD") if b else (None, "")


def _setup(side, price, entry, sl_ref, atr, label):
    """One setup: entry zone, stop-loss, two take-profits, reward:risk."""
    # stop goes behind the support/resistance, but never closer than 0.8 ATR (noise) or further than 2 ATR
    if side == "BUY":
        sl = max(min(sl_ref, entry - 0.8 * atr), entry - 2.0 * atr)
        risk = entry - sl
        tp1, tp2 = entry + 1.5 * risk, entry + 2.5 * risk
    else:
        sl = min(max(sl_ref, entry + 0.8 * atr), entry + 2.0 * atr)
        risk = sl - entry
        tp1, tp2 = entry - 1.5 * risk, entry - 2.5 * risk
    if abs(entry - price) < 0.2 * atr:
        order = f"{side} NOW (market)"
    elif (side == "BUY") == (entry < price):
        order = f"{side} LIMIT"
    else:
        order = f"{side} STOP"
    return {"side": side, "label": label, "order": order, "entry": entry,
            "zone": (entry - 0.15 * atr, entry + 0.15 * atr), "sl": sl, "tp1": tp1, "tp2": tp2, "risk": risk,
            "rr": 1.5}


def trade_plan(key, balance=None, risk_pct=1.0, a=None):
    """Complete plan: verdict, best times, plan A / plan B with entry, stop-loss, take-profits, lot size."""
    key = M._key(key)
    a = a or M.analyse(key)
    o = outlook(key, a)
    price = a["price"]
    h1 = a["tf"].get("H1", {}).get("df")
    if h1 is None:
        raise RuntimeError("no H1 price data")
    ind = M.indicators(h1).iloc[-1]
    atr = float(ind.atr)
    ema20 = float(ind.ema20)
    res = (a.get("res") or [None])[0]
    sup = (a.get("sup") or [None])[0]
    try:
        bt = best_times(key)
        verdict, why_time = timing_verdict(key, bt, o)
    except Exception as e:
        bt, verdict, why_time = None, "OK", f"timing unknown ({e})"
    setups = []
    d = o["direction"]
    if d == "UP":
        pull = max([x for x in (ema20, sup) if x and price - 1.5 * atr <= x < price], default=price - 0.5 * atr)
        setups.append(_setup("BUY", price, pull, (sup if sup and sup < pull else pull) - 0.5 * atr, atr,
                             "Plan A - buy the pullback (safer, better price)"))
        if res and res - price < 2 * atr:
            setups.append(_setup("BUY", price, res + 0.2 * atr, res - 0.8 * atr, atr,
                                 "Plan B - buy the breakout (only after a candle CLOSES above resistance)"))
    elif d == "DOWN":
        pull = min([x for x in (ema20, res) if x and price < x <= price + 1.5 * atr], default=price + 0.5 * atr)
        setups.append(_setup("SELL", price, pull, (res if res and res > pull else pull) + 0.5 * atr, atr,
                             "Plan A - sell the pullback (safer, better price)"))
        if sup and price - sup < 2 * atr:
            setups.append(_setup("SELL", price, sup - 0.2 * atr, sup + 0.8 * atr, atr,
                                 "Plan B - sell the breakdown (only after a candle CLOSES below support)"))
    elif res and sup and res - sup > 2.5 * atr:
        setups.append(_setup("SELL", price, res - 0.1 * atr, res + 0.5 * atr, atr, "Range - sell near the top"))
        setups.append(_setup("BUY", price, sup + 0.1 * atr, sup - 0.5 * atr, atr, "Range - buy near the bottom"))
        for s in setups:                         # in a range the target is the middle / other side
            s["tp1"] = (res + sup) / 2
            s["tp2"] = sup + 0.3 * atr if s["side"] == "SELL" else res - 0.3 * atr
            s["rr"] = round(abs(s["tp1"] - s["entry"]) / s["risk"], 1) if s["risk"] else 0
    warnings = []
    if o["confidence"] < 55:
        warnings.append(f"low confidence ({o['confidence']}%) - signals disagree; use a smaller size or skip")
    rsi = a["tf"].get("H1", {}).get("rsi", 50)
    if d == "UP" and rsi > 72:
        warnings.append(f"RSI {rsi:.0f} overbought - do NOT chase, wait for the pullback (Plan A)")
    if d == "DOWN" and rsi < 28:
        warnings.append(f"RSI {rsi:.0f} oversold - do NOT chase, wait for the pullback (Plan A)")
    tick = a.get("tick") or {}
    if tick.get("bid") and tick.get("ask") and tick["ask"] - tick["bid"] > 0.15 * atr:
        warnings.append("spread is wide right now - wait")
    if not setups:
        final = "NO TRADE"
        warnings.append("no clear direction and the range is too small - the best trade now is no trade")
    elif verdict in ("WAIT", "CLOSED"):
        final = "WAIT"
    elif warnings:
        final = "CAREFUL"
    else:
        final = "READY"
    if balance is None:
        balance, _ccy = account_balance()
    for s in setups:
        s["lots"], s["lots_note"] = _lot_size(key, s["entry"], s["sl"], balance, float(risk_pct or 1))
    return {"key": key, "name": a["name"], "price": price, "outlook": o, "verdict": final, "time_verdict": verdict,
            "time_reason": why_time, "best_times": bt, "setups": setups, "warnings": warnings, "atr": atr,
            "balance": balance, "risk_pct": float(risk_pct or 1), "time": time.time()}


def plan_text(p):
    f = lambda x: M.fmt(x, p["price"])
    o = p["outlook"]
    icon = {"READY": "🟢", "CAREFUL": "🟡", "WAIT": "⏳", "NO TRADE": "⛔"}[p["verdict"]]
    lines = [f"■ {p['name']}  {f(p['price'])}   {icon} {p['verdict']}",
             f"  Outlook 24h: {o['direction']} ({o['confidence']}%) - " + " | ".join(o["reasons"][:3]),
             f"  ⏰ Now: {p['time_verdict']} - {p['time_reason']}"]
    bt = p.get("best_times")
    if bt:
        lines.append("  Best times (Dubai, Mon-Fri): " + ", ".join(
            f"{s:02d}:00-{e:02d}:00 (avg move {v:.2f}%/h)" for s, e, v in bt["windows"][:3]))
        lines.append("  Quiet hours (avoid): " + ", ".join(f"{h:02d}:00" for h in sorted(bt["quiet"])))
        if bt["events"]:
            lines.append("  ⚠ News to avoid (±30 min): " + "; ".join(
                f"{M._dubai(t)} {c} {ti}" for ti, c, t, *_ in bt["events"][:4]))
    for s in p["setups"]:
        lines.append(f"  ▶ {s['label']}: {s['order']} at {f(s['entry'])} (zone {f(s['zone'][0])}-{f(s['zone'][1])})")
        lines.append(f"      Stop-loss {f(s['sl'])}  |  Take-profit 1 {f(s['tp1'])} (close half, move stop to entry)"
                     f"  |  Take-profit 2 {f(s['tp2'])}  |  reward:risk {s['rr']}:1")
        lines.append(f"      Lot size: {s['lots'] if s['lots'] else '-'}  ({s['lots_note']})")
    for w in p["warnings"]:
        lines.append(f"  ⚠ {w}")
    return "\n".join(lines)


@tool("TRADE PLAN for a symbol: is NOW a good time (sessions, news, active hours), the best Dubai times, and "
      "WHERE to BUY or SELL - entry zone, order type, stop-loss, take-profit 1/2, reward:risk and lot size for his "
      "balance and risk %. Use this whenever he asks when/where to buy or sell.",
      {"symbol": ("string", "EURUSD / GOLD / SILVER / WHEAT / any watchlist symbol (comma list allowed)"),
       "balance": ("number", "account balance (optional - read from MT5 if open)"),
       "risk_percent": ("number", "risk per trade in % (default 1)")}, required=["symbol"])
def market_trade_plan(symbol="GOLD", balance=None, risk_percent=1):
    runtime.emit("status", "Building trade plan...")
    out = []
    for k in [x.strip() for x in (symbol or "GOLD").split(",") if x.strip()]:
        runtime.check_stop()
        try:
            p = trade_plan(k, float(balance) if balance else None, risk_percent or 1)
            log_outlook(p["outlook"])
            out.append(plan_text(p))
        except Exception as e:
            out.append(f"■ {k}: error {e}")
    return ("Trade plan (rules-based; HE decides and places the order himself - SuperAI never trades):\n\n"
            + "\n\n".join(out) + "\nRules: trade inside the best times, never right before high-impact news, "
            "set the stop-loss the moment you open, risk 1-2% max." + M.DISCLAIMER)


@tool("Best TIMES to trade a symbol: its most active Dubai hours (from its own history), quiet hours, today's "
      "high-impact news to avoid, and whether NOW is a good moment.",
      {"symbol": ("string", "symbol")}, required=["symbol"])
def best_trading_times(symbol="GOLD"):
    bt = best_times(symbol)
    v, why = timing_verdict(symbol, bt)
    lines = [f"{info(symbol).get('name', symbol)} - now: {v} ({why})", "Most active hours (Dubai, Mon-Fri):"]
    for s, e, val in bt["windows"]:
        lines.append(f"  {s:02d}:00-{e:02d}:00  avg move {val:.3f}% per hour (normal {bt['avg']:.3f}%)")
    lines.append("Quiet hours: " + ", ".join(f"{h:02d}:00" for h in sorted(bt["quiet"])))
    if bt["events"]:
        lines.append("Avoid ±30 min around: " + "; ".join(f"{M._dubai(t)} {c} {ti}" for ti, c, t, *_ in bt["events"]))
    return "\n".join(lines)
