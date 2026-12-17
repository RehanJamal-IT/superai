"""
Market intelligence: EUR/USD, Gold, Silver, Wheat (and any symbol you add).

Prices : your MetaTrader 5 terminal (Pepperstone) - live ticks every second, READ-ONLY (this module never
         sends orders). Fallback: Yahoo Finance (delayed) when MT5 is not running.
News   : RSS feeds (Bloomberg, FXStreet, Investing.com, investingLive, CNBC, MarketWatch, Kitco ...) collected in the
         background; every source gets a health/speed score so you see which ones are useful.
Calendar: Forex Factory weekly calendar (high-impact events, Dubai time).
Analysis: trend on 4 timeframes, RSI/MACD/ATR, support/resistance, pivot levels, volatility-based price ranges
         ("if it goes up, X-Y is possible"), best hours to trade, and how past news moved the price.
Nothing here is a guarantee - it is probability and levels to help you decide.
"""
import calendar
import datetime as dt
import json
import math
import os
import sqlite3
import threading
import time

import numpy as np
import pandas as pd
import requests

from core.config import config, DATA_DIR
from core.runtime import runtime
from tools.registry import tool

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Dubai")
except Exception:
    TZ = dt.timezone(dt.timedelta(hours=4))
UTC = dt.timezone.utc
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128 Safari/537.36"}

DEFAULT_SYMBOLS = {
    "EURUSD": {"mt5": ["EURUSD"], "yf": "EURUSD=X", "name": "EUR/USD",
               "ccy": ["USD", "EUR"],
               "kw": ["eur", "euro", "ecb", "lagarde", "eurozone", "germany", "dollar", "usd", "fed", "powell",
                      "fomc", "payroll", "nfp", "cpi", "inflation", "treasury", "yields", "tariff"]},
    "GOLD": {"mt5": ["XAUUSD", "GOLD"], "yf": "GC=F", "name": "Gold",
             "ccy": ["USD", "CNY"],
             "kw": ["gold", "xau", "bullion", "precious", "fed", "yields", "dollar", "safe haven", "safe-haven",
                    "geopolit", "war", "central bank", "inflation", "powell", "fomc"]},
    "SILVER": {"mt5": ["XAGUSD", "SILVER"], "yf": "SI=F", "name": "Silver",
               "ccy": ["USD", "CNY"],
               "kw": ["silver", "xag", "precious", "industrial metal", "solar", "gold", "fed", "dollar"]},
    "WHEAT": {"mt5": ["WHEAT", "Wheat", "WHEAT.f", "ZW", "WHEATUSD"], "yf": "ZW=F", "name": "Wheat",
              "ccy": ["USD"],
              "kw": ["wheat", "grain", "crop", "usda", "black sea", "ukraine", "russia", "harvest", "drought",
                     "corn", "soybean", "agricultur", "wasde", "export"]},
}

DEFAULT_FEEDS = [
    ["Bloomberg Markets", "https://feeds.bloomberg.com/markets/news.rss"],
    ["Bloomberg Economics", "https://feeds.bloomberg.com/economics/news.rss"],
    ["FXStreet", "https://www.fxstreet.com/rss/news"],
    ["Investing.com Forex", "https://www.investing.com/rss/news_1.rss"],
    ["Investing.com Commodities", "https://www.investing.com/rss/news_11.rss"],
    ["investingLive (ForexLive)", "https://investinglive.com/feed"],
    ["ForexLive", "https://www.forexlive.com/feed/news"],
    ["Forex Factory News", "https://www.forexfactory.com/rss/news"],
    ["Kitco (Gold/Silver)", "https://www.kitco.com/rss/KitcoNews.xml"],
    ["CNBC Finance", "https://www.cnbc.com/id/10000664/device/rss/rss.html"],
    ["MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"],
    ["FXEmpire", "https://www.fxempire.com/api/v1/en/articles/rss/news"],
    ["DailyForex", "https://www.dailyforex.com/rss/forexnews.xml"],
    ["Yahoo Finance", "https://finance.yahoo.com/news/rssindex"],
    ["Nasdaq Commodities", "https://www.nasdaq.com/feed/rssoutbound?category=Commodities"],
]
CAL_URLS = ["https://nfs.faireconomy.media/ff_calendar_thisweek.json",
            "https://nfs.faireconomy.media/ff_calendar_nextweek.json"]


def symbols():
    s = dict(DEFAULT_SYMBOLS)
    s.update(config.get("market_symbols") or {})
    return s


def _key(sym):
    sym = (sym or "").upper().replace("/", "").replace(" ", "")
    alias = {"XAUUSD": "GOLD", "XAU": "GOLD", "XAGUSD": "SILVER", "XAG": "SILVER", "EUR": "EURUSD", "ZW": "WHEAT"}
    return alias.get(sym, sym)


# =========================================================== price data
_mt5_lock = threading.Lock()
_mt5_state = {"ok": None, "offset": 0, "names": {}}


def _mt5():
    """MetaTrader5 module attached to the running terminal, or None. Read-only use."""
    if _mt5_state["ok"] is False and time.time() - _mt5_state.get("t", 0) < 60:
        return None
    try:
        import MetaTrader5 as mt5
    except ImportError:
        _mt5_state.update(ok=False, t=time.time())
        return None
    with _mt5_lock:
        if not _mt5_state["ok"]:
            try:                                   # attach to Pepperstone MT5 specifically (if found)
                from tools import pepperstone
                path = pepperstone.find_terminal()
                running = pepperstone.is_running(path)
            except Exception:
                path, running = "", True
            if not running:                        # never start MT5 from here - only the Markets window opens it
                _mt5_state.update(ok=False, t=time.time())
                return None
            ok = mt5.initialize(path=path) if path else mt5.initialize()
            _mt5_state.update(ok=bool(ok), t=time.time())
            if not ok:
                return None
    return mt5


def _mt5_name(key):
    mt5 = _mt5()
    if not mt5:
        return None
    if key in _mt5_state["names"]:
        return _mt5_state["names"][key]
    info = symbols().get(key, {"mt5": [key]})
    for n in info.get("mt5", [key]):
        if mt5.symbol_info(n):
            mt5.symbol_select(n, True)
            _mt5_state["names"][key] = n
            return n
    # search broker's list (e.g. "Wheat" might be "WHEAT.c")
    for s in mt5.symbols_get() or []:
        if any(c.lower() in s.name.lower() for c in info.get("mt5", [key])):
            mt5.symbol_select(s.name, True)
            _mt5_state["names"][key] = s.name
            return s.name
    _mt5_state["names"][key] = None
    return None


def _server_offset_hours(mt5, name):
    """MT5 bar times are broker server time (e.g. GMT+3). Work out the offset from UTC while ticks are live."""
    t = mt5.symbol_info_tick(name)
    if t and t.time:
        off = round((t.time - time.time()) / 3600)
        fresh = abs(time.time() - (t.time - off * 3600)) < 1800
        if fresh and abs(off) <= 14:
            _mt5_state["offset"] = off
    return _mt5_state["offset"]


TF_MT5 = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 16385, "H4": 16388, "D1": 16408}
TF_YF = {"M1": ("1m", "7d"), "M5": ("5m", "60d"), "M15": ("15m", "60d"), "M30": ("30m", "60d"),
         "H1": ("60m", "730d"), "H4": ("60m", "730d"), "D1": ("1d", "5y")}


def get_bars(sym, tf="H1", n=500):
    """DataFrame index=UTC time, columns open high low close volume ; plus source string."""
    key = _key(sym)
    tf = tf.upper()
    mt5 = _mt5()
    name = _mt5_name(key) if mt5 else None
    if name:
        rates = mt5.copy_rates_from_pos(name, TF_MT5[tf], 0, int(n))
        if rates is not None and len(rates):
            off = _server_offset_hours(mt5, name)
            df = pd.DataFrame(rates)
            df["time"] = pd.to_datetime(df["time"] - off * 3600, unit="s", utc=True)
            df = df.set_index("time").rename(columns={"tick_volume": "volume"})
            return df[["open", "high", "low", "close", "volume"]], f"MT5 {name}"
    import yfinance as yf
    interval, period = TF_YF[tf]
    ticker = symbols().get(key, {}).get("yf", sym)
    df = yf.download(ticker, interval=interval, period=period, progress=False, auto_adjust=False)
    if df is None or df.empty:
        raise RuntimeError(f"No price data for {sym} (MT5 not running and Yahoo has nothing).")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
    df.index = pd.to_datetime(df.index, utc=True)
    if tf == "H4":
        df = df.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                    "volume": "sum"}).dropna()
    return df.tail(int(n)), f"Yahoo {ticker} (delayed)"


def get_tick(sym):
    """{'bid','ask','last','time'(UTC), 'source'}"""
    key = _key(sym)
    mt5 = _mt5()
    name = _mt5_name(key) if mt5 else None
    if name:
        t = mt5.symbol_info_tick(name)
        if t and t.bid:
            off = _mt5_state["offset"]
            return {"bid": t.bid, "ask": t.ask, "last": (t.bid + t.ask) / 2,
                    "time": dt.datetime.fromtimestamp(t.time - off * 3600, UTC), "source": f"MT5 {name}",
                    "digits": mt5.symbol_info(name).digits}
    df, src = get_bars(key, "M1", 3)
    return {"bid": None, "ask": None, "last": float(df["close"].iloc[-1]), "time": df.index[-1].to_pydatetime(),
            "source": src, "digits": None}


def _digits(price, d=None):
    if d:
        return d
    return 5 if price < 5 else 3 if price < 50 else 2


def fmt(x, price_ref):
    return f"{x:.{_digits(price_ref)}f}"


# =========================================================== indicators
def indicators(df):
    c, h, l = df["close"], df["high"], df["low"]
    out = pd.DataFrame(index=df.index)
    out["close"] = c
    for n in (20, 50, 200):
        out[f"ema{n}"] = c.ewm(span=n, adjust=False).mean()
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    out["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    out["macd_hist"] = macd - macd.ewm(span=9, adjust=False).mean()
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    out["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    return out


def trend(df):
    """(label, score -5..+5, details)"""
    ind = indicators(df)
    r = ind.iloc[-1]
    slope = ind["ema50"].iloc[-1] - ind["ema50"].iloc[-6] if len(ind) > 6 else 0
    score = 0
    score += 1 if r.close > r.ema50 else -1
    score += 1 if r.ema20 > r.ema50 else -1
    score += 1 if r.ema50 > r.ema200 else -1
    score += 1 if r.macd_hist > 0 else -1
    score += 1 if slope > 0 else -1
    label = {5: "STRONG UP", 4: "UP", 3: "UP", 2: "UP (weak)", 1: "SIDEWAYS", 0: "SIDEWAYS", -1: "SIDEWAYS",
             -2: "DOWN (weak)", -3: "DOWN", -4: "DOWN", -5: "STRONG DOWN"}[max(-5, min(5, score))]
    return label, score, r


def swing_levels(df, price, lookback=300, k=3):
    """Nearest resistance above and support below from swing highs/lows."""
    d = df.tail(lookback)
    hi, lo = d["high"].values, d["low"].values
    highs = [hi[i] for i in range(k, len(hi) - k) if hi[i] == max(hi[i - k:i + k + 1])]
    lows = [lo[i] for i in range(k, len(lo) - k) if lo[i] == min(lo[i - k:i + k + 1])]
    res = sorted([x for x in highs if x > price])[:3]
    sup = sorted([x for x in lows if x < price], reverse=True)[:3]
    return res, sup


def pivots(daily):
    y = daily.iloc[-2]          # yesterday (last closed day)
    p = (y.high + y.low + y.close) / 3
    return {"P": p, "R1": 2 * p - y.low, "R2": p + (y.high - y.low), "S1": 2 * p - y.high, "S2": p - (y.high - y.low)}


def ranges(daily, price):
    """Volatility-based likely ranges (about 68% of the time price stays inside)."""
    ret = np.log(daily["close"]).diff().dropna().tail(20)
    sd = float(ret.std()) if len(ret) > 5 else 0.01
    atr = float(indicators(daily)["atr"].iloc[-1])
    return {"day": (price * math.exp(-sd), price * math.exp(sd)),
            "week": (price * math.exp(-sd * math.sqrt(5)), price * math.exp(sd * math.sqrt(5))),
            "atr": atr, "sd_pct": sd * 100}


def analyse(sym):
    key = _key(sym)
    tick = get_tick(key)
    price = tick["last"]
    res = {"key": key, "name": symbols().get(key, {}).get("name", key), "price": price, "tick": tick}
    tfs = {}
    for tf, n in (("M15", 400), ("H1", 500), ("H4", 500), ("D1", 400)):
        try:
            df, src = get_bars(key, tf, n)
            label, score, r = trend(df)
            tfs[tf] = {"trend": label, "score": score, "rsi": float(r.rsi), "atr": float(r.atr), "df": df}
            res["source"] = src
        except Exception as e:
            tfs[tf] = {"error": str(e)}
    res["tf"] = tfs
    daily = tfs.get("D1", {}).get("df")
    h1 = tfs.get("H1", {}).get("df")
    if daily is not None and len(daily) > 30:
        res["pivots"] = pivots(daily)
        res["ranges"] = ranges(daily, price)
        res["day_open"] = float(daily["open"].iloc[-1])
        res["change_pct"] = (price / float(daily["close"].iloc[-2]) - 1) * 100
    if h1 is not None:
        res["res"], res["sup"] = swing_levels(h1, price)
    total = sum(v.get("score", 0) * w for v, w in zip([tfs.get(t, {}) for t in ("M15", "H1", "H4", "D1")],
                                                       (0.5, 1, 1.5, 2)))
    res["bias"] = "BULLISH" if total >= 3 else "BEARISH" if total <= -3 else "NEUTRAL / RANGE"
    res["bias_score"] = total
    return res


def report(a):
    p = a["price"]
    f = lambda x: fmt(x, p)
    lines = [f"■ {a['name']}  price {f(p)}"
             + (f"  ({a['change_pct']:+.2f}% today)" if "change_pct" in a else "")
             + f"   [{a.get('source', a['tick']['source'])}]",
             f"  Overall bias: {a['bias']} (score {a['bias_score']:+.1f})"]
    tf_txt = []
    for tf in ("M15", "H1", "H4", "D1"):
        v = a["tf"].get(tf, {})
        tf_txt.append(f"{tf}: {v['trend']} RSI {v['rsi']:.0f}" if "trend" in v else f"{tf}: n/a")
    lines.append("  Trend  " + " | ".join(tf_txt))
    if a.get("res") is not None:
        lines.append("  Resistance above: " + (", ".join(f(x) for x in a["res"]) or "none nearby")
                     + "   Support below: " + (", ".join(f(x) for x in a["sup"]) or "none nearby"))
    if "pivots" in a:
        pv = a["pivots"]
        lines.append("  Daily pivots: " + "  ".join(f"{k} {f(v)}" for k, v in pv.items()))
    if "ranges" in a:
        rg = a["ranges"]
        up_t = a["res"][0] if a.get("res") else p + rg["atr"]
        dn_t = a["sup"][0] if a.get("sup") else p - rg["atr"]
        lines.append(f"  Likely range TODAY (~68%): {f(rg['day'][0])} - {f(rg['day'][1])}   "
                     f"THIS WEEK: {f(rg['week'][0])} - {f(rg['week'][1])}   (daily ATR {f(rg['atr'])})")
        lines.append(f"  IF UP:   break above {f(up_t)} -> next area {f(up_t + rg['atr'] * 0.5)} - {f(up_t + rg['atr'])}")
        lines.append(f"  IF DOWN: break below {f(dn_t)} -> next area {f(dn_t - rg['atr'])} - {f(dn_t - rg['atr'] * 0.5)}")
    return "\n".join(lines)


# =========================================================== news + calendar store
_db_lock = threading.Lock()


def _db():
    con = sqlite3.connect(os.path.join(DATA_DIR, "market.db"), check_same_thread=False)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS news(link TEXT PRIMARY KEY, source TEXT, title TEXT, summary TEXT,
                                    published REAL, fetched REAL);
    CREATE INDEX IF NOT EXISTS idx_news_pub ON news(published);
    CREATE TABLE IF NOT EXISTS sources(url TEXT PRIMARY KEY, name TEXT, ok INTEGER DEFAULT 0, fail INTEGER DEFAULT 0,
                                       last_ok REAL, last_error TEXT, items INTEGER DEFAULT 0,
                                       new_items INTEGER DEFAULT 0, lag_min REAL);
    CREATE TABLE IF NOT EXISTS calendar(id TEXT PRIMARY KEY, title TEXT, country TEXT, time REAL, impact TEXT,
                                        forecast TEXT, previous TEXT);
    """)
    return con


def _download_feed(name, url):
    """Download + parse one RSS feed (no database lock held - slow websites never block live prices)."""
    import feedparser
    try:
        r = requests.get(url, headers=UA, timeout=20)
        r.raise_for_status()
        fp = feedparser.parse(r.content)
        if not fp.entries:
            raise RuntimeError("no items")
        return name, url, fp.entries[:60], None
    except Exception as ex:
        return name, url, None, str(ex)[:200]


def fetch_feeds():
    from concurrent.futures import ThreadPoolExecutor
    feeds = config.get("market_feeds") or DEFAULT_FEEDS
    with ThreadPoolExecutor(max_workers=8) as pool:              # all websites at the same time
        results = list(pool.map(lambda f: _download_feed(f[0], f[1]), feeds))
    now = time.time()
    total_new = 0
    with _db_lock:
        con = _db()
        for name, url, entries, err in results:
            if err:
                con.execute("""INSERT INTO sources(url,name,fail,last_error) VALUES(?,?,1,?)
                               ON CONFLICT(url) DO UPDATE SET fail=fail+1,last_error=excluded.last_error""",
                            (url, name, err))
                continue
            new, newest = 0, 0
            for e in entries:
                pub = e.get("published_parsed") or e.get("updated_parsed")
                ts = calendar.timegm(pub) if pub else now
                ts = min(ts, now)
                newest = max(newest, ts)
                link = e.get("link") or e.get("id") or e.get("title")
                cur = con.execute("INSERT OR IGNORE INTO news VALUES(?,?,?,?,?,?)",
                                  (link, name, e.get("title", ""), _clean(e.get("summary", ""))[:500], ts, now))
                new += cur.rowcount
            lag = (now - newest) / 60 if newest else None
            con.execute("""INSERT INTO sources(url,name,ok,last_ok,items,new_items,lag_min) VALUES(?,?,1,?,?,?,?)
                           ON CONFLICT(url) DO UPDATE SET ok=ok+1,last_ok=excluded.last_ok,items=excluded.items,
                           new_items=new_items+excluded.new_items,lag_min=excluded.lag_min,name=excluded.name""",
                        (url, name, now, len(entries), new, lag))
            total_new += new
        con.execute("DELETE FROM news WHERE published < ?", (now - 14 * 86400,))
        con.commit()
        con.close()
    return total_new


def _clean(html):
    import re
    return re.sub(r"<[^>]+>", " ", html or "").replace("&nbsp;", " ").strip()


def fetch_calendar():
    data = []
    for url in CAL_URLS:                      # download first, without holding the database lock
        try:
            r = requests.get(url, headers=UA, timeout=20)
            if r.status_code == 200:
                data.append(r.json())
        except Exception as ex:
            runtime.emit("error", f"calendar {url}: {ex}")
    n = 0
    with _db_lock:
        con = _db()
        for events in data:
            for ev in events:
                try:
                    t = dt.datetime.fromisoformat(ev["date"]).timestamp()
                    eid = f"{ev['title']}|{ev['country']}|{ev['date']}"
                    con.execute("INSERT OR REPLACE INTO calendar VALUES(?,?,?,?,?,?,?)",
                                (eid, ev["title"], ev["country"], t, ev.get("impact", ""), ev.get("forecast", ""),
                                 ev.get("previous", "")))
                    n += 1
                except Exception:
                    pass
        con.commit()
        con.close()
    return n


def _news(keywords=None, hours=24, limit=40):
    with _db_lock:
        con = _db()
        rows = con.execute("SELECT source,title,summary,published,link FROM news WHERE published>? "
                           "ORDER BY published DESC", (time.time() - hours * 3600,)).fetchall()
        con.close()
    out = []
    for src, title, summ, pub, link in rows:
        text = f"{title} {summ}".lower()
        hits = [k for k in keywords if k in text] if keywords else []
        if keywords and not hits:
            continue
        out.append((pub, src, title, link, len(hits)))
    return out[:limit]


def _events(hours_back=0, hours_fwd=48, impact=("High",), ccys=None):
    now = time.time()
    with _db_lock:
        con = _db()
        rows = con.execute("SELECT title,country,time,impact,forecast,previous FROM calendar WHERE time BETWEEN ? AND ? "
                           "ORDER BY time", (now - hours_back * 3600, now + hours_fwd * 3600)).fetchall()
        con.close()
    return [r for r in rows if (not impact or r[3] in impact) and (not ccys or r[1] in ccys)]


def _dubai(ts):
    return dt.datetime.fromtimestamp(ts, TZ).strftime("%a %d %b %H:%M")


# =========================================================== background watcher
class MarketWatcher(threading.Thread):
    """Collects news every 5 min, calendar every 30 min, warns before high-impact events."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.warned = set()

    def run(self):
        last_cal = 0
        while not self.stop.is_set():
            try:
                if time.time() - last_cal > 1800:
                    fetch_calendar()
                    last_cal = time.time()
                n = fetch_feeds()
                if n:
                    runtime.emit("market", f"📰 {n} new market headlines collected")
                for title, ccy, t, imp, fc, prev in _events(0, 0.5):
                    k = f"{title}{t}"
                    if k not in self.warned:
                        self.warned.add(k)
                        mins = int((t - time.time()) / 60)
                        warn = (f"⚠️ HIGH-IMPACT in {mins} min: {ccy} {title} "
                                f"(forecast {fc or '-'}, previous {prev or '-'}) - expect volatility")
                        runtime.emit("market", warn)
                        try:
                            from tools import notify
                            notify.send(warn)
                        except Exception:
                            pass
            except Exception as ex:
                runtime.emit("error", f"market watcher: {ex}")
            self.stop.wait(300)


watcher = None


def start_watcher():
    global watcher
    if watcher is None or not watcher.is_alive():
        watcher = MarketWatcher()
        watcher.start()
    try:                                   # price alerts + outlook log / accuracy grading
        from tools import market_pro
        market_pro.start()
    except Exception as e:
        runtime.emit("error", f"market pro: {e}")
    return watcher


def _ensure_data(news=True, cal=True):
    with _db_lock:
        con = _db()
        n_news = con.execute("SELECT COUNT(*) FROM news WHERE published>?", (time.time() - 6 * 3600,)).fetchone()[0]
        n_cal = con.execute("SELECT COUNT(*) FROM calendar WHERE time>?", (time.time(),)).fetchone()[0]
        con.close()
    if n_cal == 0 and cal:
        try:
            fetch_calendar()
        except Exception as e:
            runtime.emit("error", f"calendar: {e}")
    if n_news == 0 and news:
        try:
            fetch_feeds()
        except Exception as e:
            runtime.emit("error", f"news feeds: {e}")


# =========================================================== tools
DISCLAIMER = "\n(Analysis = probabilities and levels, not a guarantee. Decide your own risk.)"


@tool("Market overview for EUR/USD, Gold, Silver, Wheat (or given symbols): live price, trend on M15/H1/H4/D1, "
      "RSI, support/resistance, pivots, likely price range today/this week and IF-UP / IF-DOWN target zones.",
      {"symbols": ("string", "Comma list, default EURUSD,GOLD,SILVER,WHEAT")})
def market_overview(symbols="EURUSD,GOLD,SILVER,WHEAT"):
    runtime.emit("status", "Reading market data...")
    out = []
    for s in [x.strip() for x in (symbols or "EURUSD,GOLD,SILVER,WHEAT").split(",") if x.strip()]:
        runtime.check_stop()
        try:
            a = analyse(s)
            txt = report(a)
            try:
                from tools import market_pro
                o = market_pro.outlook(s, a)
                market_pro.log_outlook(o)
                txt += "\n  " + market_pro.outlook_text(o)
            except Exception:
                pass
            out.append(txt)
        except Exception as e:
            out.append(f"■ {s}: error {e}")
    now = dt.datetime.now(TZ).strftime("%a %d %b %Y %H:%M")
    return f"Market overview - {now} (Dubai time)\n\n" + "\n\n".join(out) + DISCLAIMER


@tool("Latest market news headlines relevant to a symbol (from Bloomberg, FXStreet, ForexLive, Investing.com, etc.).",
      {"symbol": ("string", "EURUSD / GOLD / SILVER / WHEAT or any topic word"),
       "hours": ("integer", "look back hours (default 24)")})
def market_news(symbol="GOLD", hours=24):
    _ensure_data(cal=False)
    key = _key(symbol)
    kw = symbols().get(key, {}).get("kw") or [symbol.lower()]
    rows = sorted(_news(kw, int(hours or 24), 80), key=lambda r: (-r[4], -r[0]))[:30]
    rows.sort(key=lambda r: -r[0])
    if not rows:
        return f"No {symbol} headlines in the last {hours}h yet (collector runs every 5 min)."
    return f"{len(rows)} headlines for {symbol} (Dubai time, newest first):\n" + "\n".join(
        f"- {_dubai(p)} [{s}] {t}\n  {l}" for p, s, t, l, h in rows)


@tool("Economic calendar (Forex Factory): upcoming high-impact news in Dubai time and which symbols they move.",
      {"hours": ("integer", "look ahead hours (default 48)"),
       "impact": ("string", "High (default) or High,Medium")})
def economic_calendar(hours=48, impact="High"):
    _ensure_data(news=False)
    imp = tuple(x.strip().capitalize() for x in (impact or "High").split(","))
    ev = _events(2, int(hours or 48), imp)
    if not ev:
        return "No events found (calendar not loaded yet or none in that window)."
    sym_by_ccy = {}
    for k, v in symbols().items():
        for c in v.get("ccy", []):
            sym_by_ccy.setdefault(c, []).append(v["name"])
    now = time.time()
    lines = []
    for title, ccy, t, im, fc, prev in ev:
        when = "PAST" if t < now else f"in {int((t - now) / 3600)}h{int((t - now) % 3600 / 60):02d}m"
        lines.append(f"- {_dubai(t)} ({when}) {ccy} [{im}] {title}  forecast {fc or '-'} / previous {prev or '-'}"
                     f"  -> moves: {', '.join(sym_by_ccy.get(ccy, ['(indirect)']))}")
    return "Economic calendar (Dubai time):\n" + "\n".join(lines)


@tool("How past high-impact news moved a symbol: price move 15 min and 60 min after each event (last N days).",
      {"symbol": ("string", "EURUSD / GOLD / SILVER / WHEAT"), "days": ("integer", "default 7")})
def news_impact(symbol="EURUSD", days=7):
    _ensure_data(news=False)
    key = _key(symbol)
    ccys = symbols().get(key, {}).get("ccy", ["USD"])
    evs = [e for e in _events(int(days or 7) * 24, 0, ("High",), ccys) if e[2] < time.time() - 3600]
    if not evs:
        return "No past high-impact events stored yet for this symbol (calendar starts collecting from now)."
    df, src = get_bars(key, "M5", 5000)
    out = []
    for title, ccy, t, im, fc, prev in evs:
        ts = pd.Timestamp(t, unit="s", tz="UTC")
        before = df[df.index <= ts]
        if before.empty:
            continue
        p0 = float(before["close"].iloc[-1])
        after = df[(df.index > ts)]
        if after.empty:
            continue
        p15 = float(after[after.index <= ts + pd.Timedelta(minutes=15)]["close"].iloc[-1]) if len(after) else p0
        win = after[after.index <= ts + pd.Timedelta(minutes=60)]
        p60 = float(win["close"].iloc[-1])
        hi, lo = float(win["high"].max()), float(win["low"].min())
        out.append(f"- {_dubai(t)} {ccy} {title}: 15m {(p15 / p0 - 1) * 100:+.2f}% | 60m {(p60 / p0 - 1) * 100:+.2f}% "
                   f"| 1h swing {fmt(lo, p0)}-{fmt(hi, p0)} ({(hi - lo) / p0 * 100:.2f}%)")
    return f"News impact on {symbol} ({src}):\n" + "\n".join(out) if out else "No price data around those events."


@tool("WHEN does a symbol usually move? Average move per hour of the day (Dubai time), best/quiet hours, "
      "today's trading sessions and next high-impact events.",
      {"symbol": ("string", "EURUSD / GOLD / SILVER / WHEAT"), "days": ("integer", "history days (default 60)")})
def market_timing(symbol="EURUSD", days=60):
    key = _key(symbol)
    df, src = get_bars(key, "H1", int(days or 60) * 24)
    loc = df.copy()
    loc.index = loc.index.tz_convert(TZ)
    loc["range_pct"] = (loc["high"] - loc["low"]) / loc["close"] * 100
    loc["dir"] = np.sign(loc["close"] - loc["open"])
    prof = loc.groupby(loc.index.hour).agg(avg_range=("range_pct", "mean"), up_share=("dir", lambda x: (x > 0).mean()))
    top = prof.sort_values("avg_range", ascending=False)
    lines = [f"When {symbol} moves most (Dubai time, last {days} days, {src}):"]
    for h, r in top.head(6).iterrows():
        lines.append(f"  {h:02d}:00-{(h + 1) % 24:02d}:00  avg move {r.avg_range:.3f}%  (closed up {r.up_share * 100:.0f}% of the time)")
    lines.append("Quietest hours: " + ", ".join(f"{h:02d}:00" for h in top.tail(4).index))
    wd = loc.groupby(loc.index.dayofweek)["range_pct"].mean()
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    lines.append("By weekday: " + ", ".join(f"{names[d]} {v:.3f}%" for d, v in wd.items()))
    today = dt.date.today()
    sess = []
    for nm, tzname, a, b in (("Tokyo", "Asia/Tokyo", 9, 18), ("London", "Europe/London", 8, 17),
                             ("New York", "America/New_York", 8, 17)):
        try:
            z = ZoneInfo(tzname)
            s = dt.datetime.combine(today, dt.time(a), z).astimezone(TZ)
            e = dt.datetime.combine(today, dt.time(b), z).astimezone(TZ)
            sess.append(f"{nm} {s:%H:%M}-{e:%H:%M}")
        except Exception:
            pass
    lines.append("Sessions today (Dubai): " + " | ".join(sess) + "  (London+New York overlap = usually most volatile)")
    try:
        _ensure_data()
        ev = _events(0, 36, ("High",), symbols().get(key, {}).get("ccy", ["USD"]))[:6]
        if ev:
            lines.append("Next high-impact events: " + "; ".join(f"{_dubai(t)} {c} {ti}" for ti, c, t, *_ in ev))
    except Exception:
        pass
    return "\n".join(lines)


@tool("Which news websites are working best: success rate, how fresh their news is, how many new headlines they give.")
def news_sources_report():
    with _db_lock:
        con = _db()
        rows = con.execute("SELECT name,url,ok,fail,last_ok,items,new_items,lag_min,last_error FROM sources").fetchall()
        con.close()
    if not rows:
        fetch_feeds()
        return news_sources_report()

    def score(r):
        ok, fail, new, lag = r[2], r[3], r[6] or 0, r[7] if r[7] is not None else 999
        return (ok / max(1, ok + fail)) * 50 + min(new, 200) / 4 + max(0, 30 - lag / 10)
    rows = sorted(rows, key=score, reverse=True)
    out = ["News sources ranked (best first):"]
    for r in rows:
        name, url, ok, fail, last_ok, items, new, lag, err = r
        status = f"ok {ok}/{ok + fail}, {new or 0} headlines collected, newest item {lag:.0f} min old" if ok else f"FAILING: {err}"
        out.append(f"- {name}: score {score(r):.0f} | {status}")
    return "\n".join(out)


@tool("Deep analysis of ONE symbol for a trade idea: multi-timeframe trend, levels, ranges, recent relevant news "
      "and upcoming events together.",
      {"symbol": ("string", "EURUSD / GOLD / SILVER / WHEAT")})
def market_deep_dive(symbol="GOLD"):
    parts = [market_overview(symbol).replace(DISCLAIMER, "")]
    try:
        parts.append(market_news(symbol, 12))
    except Exception as e:
        parts.append(f"news: {e}")
    try:
        parts.append(economic_calendar(36))
    except Exception as e:
        parts.append(f"calendar: {e}")
    return "\n\n".join(parts) + DISCLAIMER
