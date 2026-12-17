"""
Auto-Trade engine for SuperAI  (MetaTrader 5 / Pepperstone).

SAFETY FIRST - this trades a real trading account:
  * Master switch OFF by default (autotrade_enabled = False).
  * DEMO-ONLY by default (autotrade_demo_only = True) - it refuses to trade a
    LIVE account until you turn demo-only off yourself.
  * Every trade ALWAYS has a stop-loss. No SL -> no trade.
  * Hard guards: risk % per trade, max daily loss %, max open trades.
  * Signals come from SuperAI's own market outlook (market_pro.outlook).
  * Dec 2026: a new trade only opens when the last M15 candles move the same way;
    an open trade is CLOSED when the M15 direction clearly changes against it;
    the stop moves to entry once the trade is in profit; target >= 1.5x stop;
    30-minute wait after a close (no piling up); every close is written to the log.

This is NOT financial advice and NOT a guaranteed profit system. Most retail
auto-traders lose money. Test on DEMO for weeks before risking real money.
"""
import time
import datetime as dt

from core.config import config
from core.runtime import runtime
from tools.registry import tool

MAGIC = 555001          # tags SuperAI's own trades so we never touch your manual ones
MIN_REWARD_RISK = 1.5   # target must be at least 1.5x the stop distance (else the target is moved out)
COOLDOWN_MIN = 30       # after a trade closes, wait this long before a new trade on the same symbol
BREAKEVEN_AT = 0.5      # when profit reaches half the stop distance, move the stop to entry (+costs)
_seen_deals = set()


# ----------------------------------------------------------------- settings
def _s(key, default):
    v = config.get(key)
    return default if v is None else v


def settings():
    return {
        "enabled":        bool(_s("autotrade_enabled", False)),
        "demo_only":      bool(_s("autotrade_demo_only", True)),
        "risk_pct":       float(_s("autotrade_risk_pct", 0.5)),
        "max_daily_loss": float(_s("autotrade_max_daily_loss_pct", 3.0)),
        "max_open":       int(_s("autotrade_max_open", 2)),
        "min_prob":       int(_s("autotrade_min_prob", 65)),
        "symbols":        list(_s("autotrade_symbols", ["EURUSD", "XAUUSD"])),
        "every_min":      int(_s("autotrade_every_min", 15)),
        "news_guard":     bool(_s("autotrade_news_guard", True)),
        "news_block_min": int(_s("autotrade_news_block_min", 15)),
    }


# ----------------------------------------------------------------- MT5 access
def _mt5():
    try:
        import MetaTrader5 as mt5
    except Exception:
        return None
    try:
        if not mt5.initialize():
            return None
    except Exception:
        return None
    return mt5


def account():
    mt5 = _mt5()
    if not mt5:
        return None
    a = mt5.account_info()
    if not a:
        return None
    return {
        "login": a.login, "server": a.server, "currency": a.currency,
        "balance": a.balance, "equity": a.equity, "free_margin": a.margin_free,
        "leverage": a.leverage,
        "is_demo": (a.trade_mode == 0),      # 0 = demo, 1 = contest, 2 = real
    }


def _sym(mt5, symbol):
    """Resolve a key like EURUSD/XAUUSD to the broker's real symbol name and select it."""
    try:
        from tools import market
        name = market._mt5_name(symbol) if hasattr(market, "_mt5_name") else symbol
    except Exception:
        name = symbol
    name = name or symbol
    try:
        if mt5.symbol_info(name) is None:
            # try a few common Pepperstone variants
            for cand in (symbol, symbol + ".a", symbol + "+", "XAUUSD" if symbol.upper() in ("GOLD", "XAUUSD") else symbol):
                if mt5.symbol_info(cand):
                    name = cand
                    break
        mt5.symbol_select(name, True)
    except Exception:
        pass
    return name


# ----------------------------------------------------------------- guards
def daily_profit():
    """Realised profit of SuperAI's trades today + floating P/L (account currency)."""
    mt5 = _mt5()
    if not mt5:
        return 0.0
    total = 0.0
    try:
        start = dt.datetime.combine(dt.date.today(), dt.time.min)
        deals = mt5.history_deals_get(start, dt.datetime.now()) or []
        total += sum(d.profit for d in deals if getattr(d, "magic", 0) == MAGIC)
        total += sum(p.profit for p in (mt5.positions_get() or []) if p.magic == MAGIC)
    except Exception:
        pass
    return total


def _guard_check(st, acc):
    if not st["enabled"]:
        return "Auto-Trade is OFF (turn it on in Markets > Auto-Trade)."
    if acc is None:
        return "MetaTrader 5 is not connected. Open MT5 and log in to your Pepperstone account."
    if st["demo_only"] and not acc["is_demo"]:
        return "This is a LIVE account but Auto-Trade is set to DEMO-ONLY. Refusing to trade."
    if daily_profit() <= -abs(st["max_daily_loss"] / 100.0) * acc["balance"]:
        return f"Daily loss limit hit ({st['max_daily_loss']}% of balance). Stopping for today."
    return ""


def our_positions():
    mt5 = _mt5()
    if not mt5:
        return []
    return [p for p in (mt5.positions_get() or []) if p.magic == MAGIC]


# ----------------------------------------------------------------- lot sizing
def calc_lot(mt5, name, entry, sl, risk_amount):
    """Lot size so that hitting SL loses about risk_amount (account currency)."""
    si = mt5.symbol_info(name)
    if not si or entry is None or sl is None or entry == sl:
        return 0.0
    tick_val = si.trade_tick_value or 0
    tick_size = si.trade_tick_size or si.point or 0
    if tick_val <= 0 or tick_size <= 0:
        return 0.0
    dist = abs(entry - sl)
    ticks = dist / tick_size
    loss_per_lot = ticks * tick_val
    if loss_per_lot <= 0:
        return 0.0
    lot = risk_amount / loss_per_lot
    step = si.volume_step or 0.01
    lot = max(si.volume_min, min(si.volume_max, round(lot / step) * step))
    return round(lot, 2)


# ----------------------------------------------------------------- signal
def signal(symbol):
    """Use SuperAI's own 24h outlook. Returns dict or None.
    outlook() gives: direction UP/DOWN/RANGE, confidence, price, target1, invalidation.
    We map: SL = invalidation, TP = target1, entry = live price. """
    try:
        from tools import market_pro
        o = market_pro.outlook(symbol)
    except Exception:
        return None
    if not o:
        return None
    d = (o.get("direction") or "").upper()
    prob = int(o.get("confidence") or 0)
    entry = o.get("price")
    sl = o.get("invalidation")
    tp = o.get("target1")
    if d == "UP":
        side = "BUY"
    elif d == "DOWN":
        side = "SELL"
    else:
        return None                      # RANGE = no trade
    if not (entry and sl and tp):
        return None
    entry, sl, tp = float(entry), float(sl), float(tp)
    # sanity: SL and TP must be on the correct sides
    if side == "BUY" and not (sl < entry < tp):
        return None
    if side == "SELL" and not (tp < entry < sl):
        return None
    why = " | ".join(o.get("reasons") or [])[:300]
    risk = abs(entry - sl)
    if abs(tp - entry) < MIN_REWARD_RISK * risk:      # old bug: target was 0-4 pips, stop 26 pips
        tp = entry + MIN_REWARD_RISK * risk if side == "BUY" else entry - MIN_REWARD_RISK * risk
        why = (f"target moved to {MIN_REWARD_RISK}x the stop | " + why)[:300]
    return {"dir": side, "entry": entry, "sl": sl, "tp": round(tp, 5), "prob": prob, "why": why}


# ----------------------------------------------------------------- M15 candle check ("look at the chart")
def m15_view(symbol):
    """Read the last CLOSED M15 candles (same as looking at the M15 chart).
    Returns dict: label, score (-5..+5), ups/downs in last 3 candles, close vs EMA20."""
    from tools import market as M
    df, _ = M.get_bars(symbol, "M15", 300)
    closed = df.iloc[:-1]                               # the last candle is still forming
    ind = M.indicators(closed)
    label, score, _ = M.trend(closed)
    last3 = closed.tail(3)
    ups = int((last3["close"] > last3["open"]).sum())
    c, e20 = float(closed["close"].iloc[-1]), float(ind["ema20"].iloc[-1])
    text = (f"M15 {label} ({int(score):+d}), last 3 candles {ups} up / {3 - ups} down, "
            f"price {'above' if c > e20 else 'below'} EMA20")
    return {"label": label, "score": int(score), "ups": ups, "downs": 3 - ups,
            "above20": c > e20, "text": text}


def m15_agrees(symbol, side):
    """Before a NEW trade: the M15 candles must already move the same way."""
    try:
        v = m15_view(symbol)
    except Exception as e:
        return False, f"could not read M15 candles ({e})"
    if side == "SELL":
        ok = v["score"] <= -1 and v["downs"] >= 2 and not v["above20"]
    else:
        ok = v["score"] >= 1 and v["ups"] >= 2 and v["above20"]
    return ok, v["text"]


def m15_turned_against(symbol, side):
    """For an OPEN trade: has the M15 direction clearly changed against it?"""
    try:
        v = m15_view(symbol)
    except Exception:
        return False, ""
    if side == "SELL":
        bad = v["score"] >= 2 and v["ups"] >= 2 and v["above20"]
    else:
        bad = v["score"] <= -2 and v["downs"] >= 2 and not v["above20"]
    return bad, v["text"]


# ----------------------------------------------------------------- place / close
def place(symbol, sig, st, acc):
    mt5 = _mt5()
    if not mt5:
        return "MT5 not connected."
    name = _sym(mt5, symbol)
    tick = mt5.symbol_info_tick(name)
    if not tick:
        return f"No price for {name}."
    price = tick.ask if sig["dir"] == "BUY" else tick.bid
    risk_amount = abs(st["risk_pct"] / 100.0) * acc["balance"]
    lot = calc_lot(mt5, name, price, sig["sl"], risk_amount)
    if lot <= 0:
        return f"Lot size came out 0 for {name} - skipped."
    otype = mt5.ORDER_TYPE_BUY if sig["dir"] == "BUY" else mt5.ORDER_TYPE_SELL
    req = {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": name, "volume": lot, "type": otype,
        "price": price, "sl": sig["sl"], "tp": sig["tp"], "deviation": 20,
        "magic": MAGIC, "comment": "SuperAI auto", "type_time": mt5.ORDER_TIME_GTC,
    }
    for filling in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN):
        req["type_filling"] = filling
        r = mt5.order_send(req)
        if r and r.retcode == mt5.TRADE_RETCODE_DONE:
            msg = (f"✅ {sig['dir']} {lot} {name} @ {price} | SL {sig['sl']} TP {sig['tp']} "
                   f"(risk {st['risk_pct']}%, {sig['prob']}%)")
            runtime.emit("alert", "🤖 " + msg)
            return msg
    code = getattr(r, "retcode", None)
    hint = ""
    if code == 10027:
        hint = " -> In MT5 press the 'Algo Trading' button (top toolbar) so it is GREEN."
    elif code == 10018:
        hint = " -> Market is closed (weekend/holiday)."
    elif code in (10019,):
        hint = " -> Not enough money / margin."
    elif r is None:
        hint = f" -> MT5 error {mt5.last_error()}"
    return f"Order rejected for {name}: retcode {code} {getattr(r, 'comment', 'unknown')}{hint}"


def close(ticket, why=""):
    mt5 = _mt5()
    if not mt5:
        return "MT5 not connected."
    pos = [p for p in (mt5.positions_get() or []) if p.ticket == ticket]
    if not pos:
        return "Position not found."
    p = pos[0]
    tick = mt5.symbol_info_tick(p.symbol)
    price = tick.bid if p.type == mt5.ORDER_TYPE_BUY else tick.ask
    otype = mt5.ORDER_TYPE_SELL if p.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
    req = {"action": mt5.TRADE_ACTION_DEAL, "symbol": p.symbol, "volume": p.volume,
           "type": otype, "position": p.ticket, "price": price, "deviation": 20,
           "magic": MAGIC, "comment": "SuperAI close"}
    for filling in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN):
        req["type_filling"] = filling
        r = mt5.order_send(req)
        if r and r.retcode == mt5.TRADE_RETCODE_DONE:
            runtime.emit("alert", f"🤖 Closed {p.symbol} #{p.ticket} ({why}) P/L {p.profit:.2f}")
            return f"Closed {p.symbol} #{p.ticket} ({why})."
    return f"Close rejected for {p.symbol}: {getattr(r, 'comment', 'unknown')}"


def _breakeven(p):
    """Move the stop to entry (+ commission) once the profit reaches half the stop distance."""
    mt5 = _mt5()
    if not mt5 or not p.sl:
        return ""
    tick = mt5.symbol_info_tick(p.symbol)
    si = mt5.symbol_info(p.symbol)
    if not tick or not si:
        return ""
    buy = p.type == 0
    now_px = tick.bid if buy else tick.ask
    risk = abs(p.price_open - p.sl)
    gain = (now_px - p.price_open) if buy else (p.price_open - now_px)
    per_price = (si.trade_tick_value / si.trade_tick_size * p.volume) if si.trade_tick_size else 0
    comm = float(_s("assistant_commission_per_001_side", 0.12)) * (p.volume / 0.01) * 2
    pad = comm / per_price if per_price else 0
    be = round(p.price_open + pad if buy else p.price_open - pad, si.digits)
    already = (p.sl >= be) if buy else (p.sl <= be)
    if already or risk <= 0 or gain < BREAKEVEN_AT * risk:
        return ""
    r = mt5.order_send({"action": mt5.TRADE_ACTION_SLTP, "position": p.ticket, "symbol": p.symbol,
                        "sl": be, "tp": p.tp, "magic": MAGIC})
    if r and r.retcode == mt5.TRADE_RETCODE_DONE:
        return f"{p.symbol} #{p.ticket}: stop moved to entry {be} (trade can no longer lose)"
    return f"{p.symbol} #{p.ticket}: could not move stop to entry ({getattr(r, 'comment', 'error')})"


def _recent_deals(hours=24):
    mt5 = _mt5()
    if not mt5:
        return []
    try:
        start = dt.datetime.now() - dt.timedelta(hours=hours)
        deals = mt5.history_deals_get(start, dt.datetime.now() + dt.timedelta(hours=12)) or []
        return [d for d in deals if getattr(d, "magic", 0) == MAGIC and d.entry == mt5.DEAL_ENTRY_OUT]
    except Exception:
        return []


def _closed_report():
    """Log every SuperAI trade that closed since the last scan (by stop, target or SuperAI)."""
    out = []
    reasons = {4: "stop-loss", 5: "take-profit", 3: "SuperAI/expert", 0: "manual"}
    for d in _recent_deals(48):
        if d.ticket in _seen_deals:
            continue
        _seen_deals.add(d.ticket)
        total = d.profit + getattr(d, "commission", 0) + getattr(d, "swap", 0)
        out.append(f"CLOSED {d.symbol} at {d.price} by {reasons.get(d.reason, 'other')} | "
                   f"P/L {total:+.2f} (incl. commission)")
    return out


def _cooling(name):
    """Minutes left before a new trade is allowed on this symbol, 0 if free."""
    now = time.time()
    last = max([d.time for d in _recent_deals(2) if d.symbol == name] or [0])
    if not last:
        return 0
    # deal.time is broker server time; compare using the newest tick's clock
    mt5 = _mt5()
    t = mt5.symbol_info_tick(name) if mt5 else None
    server_now = t.time if t and t.time else now
    left = COOLDOWN_MIN - (server_now - last) / 60
    return max(0, int(left))


# ----------------------------------------------------------------- one cycle
def run_once():
    """One pass: review open trades, then look for a new one. Returns a short log."""
    st = settings()
    acc = account()
    g = _guard_check(st, acc)
    if g:
        return g
    log = []

    # 0) report trades that closed since the last scan (stop / target)
    if not _seen_deals:                     # first scan after start: don't re-report old closes
        for d in _recent_deals(48):
            _seen_deals.add(d.ticket)
    log += _closed_report()

    # 1) review our open positions - close when the M15 direction changes against them
    open_pos = our_positions()
    for p in open_pos:
        want = "BUY" if p.type == 0 else "SELL"
        turned, why = m15_turned_against(p.symbol, want)
        if turned:
            log.append(close(p.ticket, f"direction changed on M15: {why} | P/L {p.profit:+.2f}"))
            continue
        sig = signal(p.symbol)
        if sig and sig["dir"] != want and sig["prob"] >= st["min_prob"]:
            log.append(close(p.ticket, f"outlook flipped to {sig['dir']} | P/L {p.profit:+.2f}"))
            continue
        be = _breakeven(p)
        if be:
            log.append(be)

    # 2) look for a new trade (respect max open)
    open_pos = our_positions()
    if len(open_pos) >= st["max_open"]:
        log.append(f"Max open trades ({st['max_open']}) reached - waiting.")
        return "\n".join(log) or "Holding - max trades open."
    held = {p.symbol for p in open_pos}
    for key in st["symbols"]:
        try:
            from tools import market
            name = market._mt5_name(key) if hasattr(market, "_mt5_name") else key
        except Exception:
            name = key
        if name in held:
            continue
        wait = _cooling(name)
        if wait:
            log.append(f"{key}: waiting {wait} min after the last trade closed (no piling up).")
            continue
        sig = signal(key)
        if sig and sig["prob"] >= st["min_prob"]:
            nb = news_block(key)
            if nb:
                log.append(f"{key}: skipped - {nb}")
                continue
            ok, why = m15_agrees(key, sig["dir"])
            if not ok:
                log.append(f"{key}: {sig['dir']} {sig['prob']}% but M15 candles do not agree yet -> no trade | {why}")
                continue
            log.append(place(key, sig, st, acc) + f" | {why}")
            break   # one new trade per cycle
        else:
            log.append(f"{key}: no good setup (need >= {st['min_prob']}% and clear direction).")
    return "\n".join(log) or "Scanned - nothing to do."


# ----------------------------------------------------------------- background loop
_thread = None


def _log(text):
    """Every scan result goes to logs/autotrade.log, so you can always see WHY it did or did not trade."""
    try:
        import os
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, "autotrade.log")
        if os.path.exists(f) and os.path.getsize(f) > 2_000_000:      # keep it small
            os.replace(f, f + ".old")
        with open(f, "a", encoding="utf-8") as fh:
            stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            for line in (text or "-").splitlines():
                fh.write(f"{stamp}  {line}\n")
    except Exception:
        pass


def start_loop():
    import threading

    def loop():
        while True:
            try:
                if settings()["enabled"]:
                    res = run_once()
                    _log(res)
                    low = (res or "").lower()
                    if any(w in low for w in ("rejected", "not connected", "no price", "refusing", "lot size came out 0")):
                        runtime.emit("alert", "🤖 Auto-Trade problem: " + res.splitlines()[-1][:200])
            except Exception as e:
                _log(f"ERROR {e}")
                runtime.emit("alert", f"Auto-Trade error: {e}")
            time.sleep(max(60, settings()["every_min"] * 60))

    global _thread
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=loop, daemon=True)
        _thread.start()
    return _thread


# ----------------------------------------------------------------- tools (chat)
@tool("Auto-Trade STATUS: whether it is on, demo/live, balance, open SuperAI trades and today's P/L.")
def autotrade_status():
    st = settings()
    acc = account()
    lines = [f"Auto-Trade: {'ON' if st['enabled'] else 'OFF'} | "
             f"{'DEMO-only' if st['demo_only'] else 'LIVE allowed'} | risk {st['risk_pct']}%/trade | "
             f"max {st['max_open']} open | symbols {', '.join(st['symbols'])}"]
    if acc:
        lines.append(f"Account {acc['login']} ({'DEMO' if acc['is_demo'] else 'LIVE'}) {acc['server']} | "
                     f"balance {acc['balance']} {acc['currency']} | equity {acc['equity']}")
        lines.append(f"Today's P/L (SuperAI trades): {daily_profit():.2f} {acc['currency']}")
        pos = our_positions()
        lines.append(f"Open SuperAI trades: {len(pos)}")
        for p in pos:
            lines.append(f"  {p.symbol} {'BUY' if p.type == 0 else 'SELL'} {p.volume} | P/L {p.profit:.2f}")
    else:
        lines.append("MetaTrader 5 not connected - open MT5 and log in.")
    return "\n".join(lines)


@tool("Turn Auto-Trade ON or OFF.", {"on": ("boolean", "true = start, false = stop")})
def autotrade_set(on):
    config.set("autotrade_enabled", bool(on))
    if on:
        start_loop()
    return f"Auto-Trade is now {'ON' if on else 'OFF'}."


@tool("Run ONE Auto-Trade scan now (review open trades + maybe open one new trade, within the guards).")
def autotrade_scan():
    return run_once()


# ----------------------------------------------------------------- news guard + daily lock
def _ccys(symbol):
    try:
        from tools import market_pro as P
        return P.info(symbol).get("ccy", [])
    except Exception:
        return []


def news_block(symbol, mins=None):
    """Reason string if a HIGH-impact event for this symbol's currencies is within +/- mins, else ''."""
    st = settings()
    if not st.get("news_guard", True):
        return ""
    mins = int(mins if mins is not None else st.get("news_block_min", 15))
    try:
        from tools import market as M
        ccys = _ccys(symbol) or None
        now = time.time()
        ev = M._events(hours_back=mins / 60.0, hours_fwd=mins / 60.0, impact=("High",), ccys=ccys)
        for title, ccy, t, im, fc, prev in ev:
            if abs(t - now) <= mins * 60:
                return f"high-impact {ccy} news near ({title}) at {M._dubai(t)}"
    except Exception:
        return ""
    return ""


def next_news(symbols=None, hours=8):
    """Short text of the nearest upcoming HIGH-impact events for the watchlist currencies."""
    try:
        from tools import market as M
        st = settings()
        syms = symbols or st["symbols"]
        ccys = set()
        for s_ in syms:
            ccys.update(_ccys(s_))
        ev = M._events(hours_back=0, hours_fwd=hours, impact=("High",), ccys=list(ccys) or None)
        now = time.time()
        out = []
        for title, ccy, t, im, fc, prev in ev[:4]:
            m = int((t - now) / 60)
            when = f"in {m}m" if 0 <= m < 180 else M._dubai(t)
            out.append(f"{ccy} {title} ({when})")
        return "; ".join(out) if out else "no high-impact news in the next few hours"
    except Exception:
        return ""


def locked_today():
    """(locked, daily_pl, limit, currency) - is the daily loss limit hit?"""
    st = settings()
    acc = account()
    if not acc:
        return False, 0.0, 0.0, ""
    dp = daily_profit()
    limit = -abs(st["max_daily_loss"] / 100.0) * acc["balance"]
    return (dp <= limit), dp, limit, acc["currency"]


def guards_report():
    """Human-readable safety status for the Auto-Trade tab."""
    st = settings()
    locked, dp, limit, ccy = locked_today()
    lines = []
    if ccy:
        head = "LOCKED for today" if locked else "Within daily limit"
        icon = "🔒" if locked else "🔓"
        lines.append(f"{icon} {head} - today P/L {dp:+.2f} {ccy} (daily loss limit {limit:.2f})")
    else:
        lines.append("MT5 not connected - cannot read today's P/L.")
    lines.append("Next high-impact news: " + (next_news() or "-"))
    lines.append(f"News guard: {'ON' if st.get('news_guard', True) else 'OFF'} "
                 f"(pause +/-{st.get('news_block_min', 15)} min around red news)")
    return "\n".join(lines)
