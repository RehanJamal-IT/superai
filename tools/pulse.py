"""📡 Pulse engine - the PulseAgentEA v1.20 logic running INSIDE SuperAI (Python), no MT5 EA needed.

Logic (same as the EA):
  * SMA(5) vs SMA(20) on M15, H1 and D1, on the last CLOSED candle.
  * ADX filter: a timeframe only votes if ADX >= 20 (trending, not choppy).
  * 2 of 3 timeframes agree -> signal; 3 of 3 -> bigger lot.
  * RSI(H1) filter: no fresh BUY when RSI >= 70, no fresh SELL when RSI <= 30.
  * News filter: no new trade +/- 30 min around HIGH-impact news (SuperAI's Forex Factory calendar).
  * Cooldown: 60 min after a close before a new entry on that symbol.
  * SL = 1.2 x ATR(H1), TP = 2.0 x ATR(H1); trailing stop 1.0 x ATR once 1.0 x ATR in profit;
    close early if the signal flips against the trade.

Mode:
  * VIRTUAL (default): paper trades only - results go to data/pulse/trades.csv so you can judge it honestly.
  * LIVE: only if config "pulse_live" = True AND the MT5 account is a DEMO while Auto-Trade demo-only is on.
Data comes from MT5 when it is open (broker prices), otherwise from Yahoo (delayed).
Not financial advice; moving-average systems have failed honest tests before - judge it after 50+ trades.
"""
import csv
import datetime as dt
import json
import os
import threading
import time

import numpy as np
import pandas as pd

from core.config import config
from core.runtime import runtime

MAGIC = 990066
HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HOME, "data", "pulse")
LOG = os.path.join(HOME, "logs", "pulse.log")

DEFAULTS = {
    "enabled": True, "live": False, "symbols": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD"],
    "fast": 5, "slow": 20, "atr": 14, "sl_atr": 1.2, "tp_atr": 2.0, "trail_atr": 1.0, "trail_start_atr": 1.0,
    "lot_min": 0.01, "lot_max": 0.02, "every_sec": 30,
    "adx_filter": True, "adx_period": 14, "adx_min": 20.0,
    "rsi_filter": True, "rsi_period": 14, "rsi_ob": 70.0, "rsi_os": 30.0,
    "news_filter": True, "news_min": 30, "cooldown_min": 60,
}


def S(k):
    v = config.get("pulse_" + k)
    return DEFAULTS[k] if v is None else v


def _log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S  ") + msg + "\n")
    except Exception:
        pass


# ----------------------------------------------------------------- indicators
def sma(c, n):
    return c.rolling(n).mean()


def atr(df, n):
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def adx(df, n):
    h, l = df["high"], df["low"]
    up, dn = h.diff(), -l.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    ndm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    a = atr(df, n)
    pdi = 100 * pdm.ewm(alpha=1 / n, adjust=False).mean() / a
    ndi = 100 * ndm.ewm(alpha=1 / n, adjust=False).mean() / a
    dx = (100 * (pdi - ndi).abs() / (pdi + ndi)).replace([np.inf, -np.inf], np.nan).fillna(0)
    return dx.ewm(alpha=1 / n, adjust=False).mean()


def rsi(c, n):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100)


# ----------------------------------------------------------------- data
def bars(key, tf, n=300):
    from tools import market as M
    try:
        df, src = M.get_bars(key, tf, n)
    except Exception:
        if key in M.symbols():
            raise
        df, src = M.get_bars(key + "=X", tf, n)      # Yahoo name for pairs not in SuperAI's list
    return df, src


def ccys(key):
    try:
        from tools import market_pro as P
        c = P.info(key).get("ccy") or []
        if c:
            return list(c)
    except Exception:
        pass
    k = key.upper()
    return [k[:3], k[3:6]] if len(k) >= 6 else []


def news_block(key):
    if not S("news_filter"):
        return ""
    try:
        from tools import market as M
        m = int(S("news_min"))
        now = time.time()
        for title, ccy, t, im, fc, prev in M._events(hours_back=m / 60, hours_fwd=m / 60, impact=("High",), ccys=ccys(key)):
            if abs(t - now) <= m * 60:
                return f"news: {ccy} {title} {M._dubai(t)}"
    except Exception:
        pass
    return ""


def next_news():
    try:
        from tools import market as M
        allc = sorted({c for k in S("symbols") for c in ccys(k)})
        ev = M._events(hours_back=0, hours_fwd=24, impact=("High",), ccys=allc)
        if ev:
            title, ccy, t, *_ = ev[0]
            return f"{ccy} {title} {M._dubai(t)} (in {int((t - time.time()) / 60)} min)"
    except Exception:
        pass
    return "none in the next 24 h"


def price(key, last_close):
    """(bid, ask) - MT5 live tick when available, else the last close (no spread)."""
    try:
        from tools import market as M
        t = M.get_tick(key)
        if t.get("bid"):
            return float(t["bid"]), float(t["ask"])
    except Exception:
        pass
    return last_close, last_close


def calc_profit(key, side, lot, entry, exit_):
    diff = (exit_ - entry) if side == "BUY" else (entry - exit_)
    try:
        from tools import market as M
        mt5 = M._mt5()
        name = M._mt5_name(key) if mt5 else None
        if name:
            ot = mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL
            p = mt5.order_calc_profit(ot, name, lot, entry, exit_)
            if p is not None:
                return float(p)
    except Exception:
        pass
    k = key.upper()
    if k in ("GOLD", "XAUUSD"):
        return diff * 100 * lot
    if k in ("SILVER", "XAGUSD"):
        return diff * 5000 * lot
    if k.endswith("USD"):
        return diff * 100_000 * lot
    if k.startswith("USD") and exit_:
        return diff * 100_000 * lot / exit_
    return diff * 100_000 * lot


# ----------------------------------------------------------------- state + files
_lock = threading.Lock()
_state = {"pos": {}, "last_exit": {}, "last_log": {}}


def _load_state():
    try:
        with open(os.path.join(DATA, "state.json"), encoding="utf-8") as f:
            _state.update(json.load(f))
    except Exception:
        pass


def _save_state():
    try:
        os.makedirs(DATA, exist_ok=True)
        tmp = os.path.join(DATA, "state.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"pos": _state["pos"], "last_exit": _state["last_exit"]}, f)
        os.replace(tmp, os.path.join(DATA, "state.json"))
    except Exception:
        pass


def _append_trade(row):
    os.makedirs(DATA, exist_ok=True)
    f = os.path.join(DATA, "trades.csv")
    new = not os.path.exists(f)
    with open(f, "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["opened", "closed", "symbol", "side", "lot", "entry", "exit", "reason", "profit", "mode"])
        w.writerow(row)


def _once(key, msg):
    if _state["last_log"].get(key) != msg:
        _state["last_log"][key] = msg
        _log(f"{key}: {msg}")


def _fmt(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%Y.%m.%d %H:%M")


# ----------------------------------------------------------------- live mode (MT5) - off by default
def _live_ok():
    if not S("live"):
        return False, "VIRTUAL"
    try:
        from tools import autotrade as AT
        acc = AT.account()
        if not acc:
            return False, "VIRTUAL (MT5 not connected)"
        if bool(config.get("autotrade_demo_only", True)) and not acc["is_demo"]:
            return False, "VIRTUAL (live account blocked by demo-only)"
        return True, "LIVE (demo)" if acc["is_demo"] else "LIVE"
    except Exception as e:
        return False, f"VIRTUAL ({e})"


def _live_send(key, side, lot, sl, tp):
    from tools import autotrade as AT
    mt5 = AT._mt5()
    name = AT._sym(mt5, key)
    tick = mt5.symbol_info_tick(name)
    px = tick.ask if side == "BUY" else tick.bid
    req = {"action": mt5.TRADE_ACTION_DEAL, "symbol": name, "volume": lot,
           "type": mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL, "price": px, "sl": sl, "tp": tp,
           "deviation": 20, "magic": MAGIC, "comment": "SuperAI Pulse", "type_time": mt5.ORDER_TIME_GTC}
    for filling in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN):
        req["type_filling"] = filling
        r = mt5.order_send(req)
        if r and r.retcode == mt5.TRADE_RETCODE_DONE:
            return f"LIVE {side} {lot} {name} @ {px}"
    return f"LIVE order rejected for {name}: {getattr(r, 'retcode', None)} {getattr(r, 'comment', '')}"


def _live_positions():
    from tools import autotrade as AT
    mt5 = AT._mt5()
    return mt5, [p for p in (mt5.positions_get() or []) if p.magic == MAGIC] if mt5 else []


# ----------------------------------------------------------------- one scan
def scan():
    """One pass over all symbols. Writes data/pulse/status.json. Returns the status dict."""
    with _lock:
        if not _state["pos"] and not _state["last_exit"]:
            _load_state()
        live, mode = _live_ok()
        out = {"time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "mode": mode, "magic": MAGIC,
               "nextNews": next_news() if S("news_filter") else "news filter off", "symbols": [], "source": ""}
        fast, slow, n_atr = int(S("fast")), int(S("slow")), int(S("atr"))
        for key in S("symbols"):
            key = key.strip().upper()
            row = {"sym": key, "bid": "-", "m15": "-", "h1": "-", "d1": "-", "adx": "-", "rsi": "-",
                   "signal": "wait", "agree": 0, "block": "", "position": ""}
            try:
                dirs, adx_h1, h1df, src = [], 0.0, None, ""
                for tf in ("M15", "H1", "D1"):
                    df, src = bars(key, tf, 300)
                    if len(df) < slow + 30:
                        raise RuntimeError(f"not enough {tf} data")
                    c = df["close"]
                    f_, s_ = sma(c, fast).iloc[-2], sma(c, slow).iloc[-2]          # last CLOSED candle
                    d = "UP" if f_ > s_ else "DOWN" if f_ < s_ else "flat"
                    a = float(adx(df, int(S("adx_period"))).iloc[-2])
                    if S("adx_filter") and a < float(S("adx_min")):
                        d = "flat"
                    dirs.append(d)
                    if tf == "H1":
                        adx_h1, h1df = a, df
                out["source"] = src
                up, dn = dirs.count("UP"), dirs.count("DOWN")
                signal = "BUY" if up >= 2 else "SELL" if dn >= 2 else "wait"
                agree = max(up, dn)
                a_h1 = float(atr(h1df, n_atr).iloc[-2])
                r_h1 = float(rsi(h1df["close"], int(S("rsi_period"))).iloc[-2])
                bid, ask = price(key, float(h1df["close"].iloc[-1]))
                digits = 3 if key.endswith("JPY") else 2 if key in ("GOLD", "XAUUSD") else 5
                block = ""
                if S("rsi_filter") and ((signal == "BUY" and r_h1 >= float(S("rsi_ob"))) or
                                        (signal == "SELL" and r_h1 <= float(S("rsi_os")))):
                    block = "RSI exhausted"
                if not block:
                    block = news_block(key)
                if not block and time.time() - _state["last_exit"].get(key, 0) < int(S("cooldown_min")) * 60:
                    block = "cooldown after close"
                row.update({"bid": round(bid, digits), "m15": dirs[0], "h1": dirs[1], "d1": dirs[2],
                            "adx": round(adx_h1, 1), "rsi": round(r_h1, 1), "signal": signal, "agree": agree,
                            "block": block})
                row["position"] = _manage(key, signal, agree, a_h1, bid, ask, digits, block, live)
            except Exception as e:
                row["block"] = f"error: {e}"[:120]
            out["symbols"].append(row)
        _save_state()
        try:
            os.makedirs(DATA, exist_ok=True)
            with open(os.path.join(DATA, "status.json"), "w", encoding="utf-8") as f:
                json.dump(out, f)
        except Exception:
            pass
        return out


def _manage(key, signal, agree, a, bid, ask, digits, block, live):
    sl_m, tp_m, tr_m, tr_s = float(S("sl_atr")), float(S("tp_atr")), float(S("trail_atr")), float(S("trail_start_atr"))
    if live:
        mt5, poss = _live_positions()
        pos = next((p for p in poss if key in p.symbol), None)
        if pos:
            is_buy = pos.type == 0
            if (is_buy and signal == "SELL") or (not is_buy and signal == "BUY"):
                from tools import autotrade as AT
                _once(key, AT.close(pos.ticket, "Pulse: signal reversed"))
                _state["last_exit"][key] = time.time()
                return "closed (reversal)"
            prof = (pos.price_current - pos.price_open) if is_buy else (pos.price_open - pos.price_current)
            if a > 0 and prof >= a * tr_s:
                ns = round(pos.price_current - a * tr_m if is_buy else pos.price_current + a * tr_m, digits)
                if (is_buy and ns > pos.sl) or (not is_buy and (pos.sl == 0 or ns < pos.sl)):
                    mt5.order_send({"action": mt5.TRADE_ACTION_SLTP, "position": pos.ticket, "symbol": pos.symbol,
                                    "sl": ns, "tp": pos.tp, "magic": MAGIC})
            return f"LIVE {'BUY' if is_buy else 'SELL'} {pos.volume} @ {pos.price_open} P/L {pos.profit:+.2f}"
        if signal == "wait" or a <= 0:
            return ""
        if block:
            _once(key, f"skip {signal} - {block}")
            return ""
        lot = float(S("lot_max")) if agree >= 3 else float(S("lot_min"))
        px = ask if signal == "BUY" else bid
        d = 1 if signal == "BUY" else -1
        msg = _live_send(key, signal, lot, round(px - d * a * sl_m, digits), round(px + d * a * tp_m, digits))
        _once(key, msg)
        runtime.emit("alert", "📡 Pulse: " + msg)
        return msg

    # ---------------- VIRTUAL
    p = _state["pos"].get(key)
    if p:
        reason = ""
        if p["side"] == "BUY":
            reason = "SL" if bid <= p["sl"] else "TP" if bid >= p["tp"] else ""
        else:
            reason = "SL" if ask >= p["sl"] else "TP" if ask <= p["tp"] else ""
        if not reason and ((p["side"] == "BUY" and signal == "SELL") or (p["side"] == "SELL" and signal == "BUY")):
            reason = "reversal"
        if reason:
            exit_ = p["sl"] if reason == "SL" else p["tp"] if reason == "TP" else (bid if p["side"] == "BUY" else ask)
            pr = calc_profit(key, p["side"], p["lot"], p["entry"], exit_)
            _append_trade([_fmt(p["opened"]), _fmt(time.time()), key, p["side"], p["lot"], round(p["entry"], digits),
                           round(exit_, digits), reason, round(pr, 2), "VIRTUAL"])
            _log(f"{key}: VIRTUAL closed {p['side']} at {exit_:.{digits}f} ({reason}) result {pr:+.2f}")
            runtime.emit("alert", f"📡 Pulse (virtual): closed {p['side']} {key} ({reason}) {pr:+.2f}")
            del _state["pos"][key]
            _state["last_exit"][key] = time.time()
            return f"closed ({reason}) {pr:+.2f}"
        if a > 0:
            prof = (bid - p["entry"]) if p["side"] == "BUY" else (p["entry"] - ask)
            if prof >= a * tr_s:
                if p["side"] == "BUY":
                    p["sl"] = max(p["sl"], bid - a * tr_m)
                else:
                    p["sl"] = min(p["sl"], ask + a * tr_m)
        pr = calc_profit(key, p["side"], p["lot"], p["entry"], bid if p["side"] == "BUY" else ask)
        return f"virtual {p['side']} {p['lot']} @ {p['entry']:.{digits}f} SL {p['sl']:.{digits}f} P/L {pr:+.2f}"

    if signal == "wait" or a <= 0:
        return ""
    if block:
        _once(key, f"skip {signal} - {block}")
        return ""
    d = 1 if signal == "BUY" else -1
    entry = ask if signal == "BUY" else bid
    lot = float(S("lot_max")) if agree >= 3 else float(S("lot_min"))
    _state["pos"][key] = {"side": signal, "entry": entry, "sl": entry - d * a * sl_m, "tp": entry + d * a * tp_m,
                          "lot": lot, "opened": time.time()}
    msg = (f"VIRTUAL opened {signal} {lot} @ {entry:.{digits}f} SL {entry - d * a * sl_m:.{digits}f} "
           f"TP {entry + d * a * tp_m:.{digits}f} ({agree}/3)")
    _once(key, msg)
    runtime.emit("alert", f"📡 Pulse: {key} {msg}")
    return msg


# ----------------------------------------------------------------- background loop
_thread = None


def start():
    global _thread
    if _thread is not None and _thread.is_alive():
        return _thread

    def loop():
        _log("Pulse engine started")
        while True:
            try:
                if S("enabled"):
                    scan()
            except Exception as e:
                _log(f"ERROR {e}")
            time.sleep(max(15, int(S("every_sec"))))

    _thread = threading.Thread(target=loop, daemon=True, name="pulse")
    _thread.start()
    return _thread


def running():
    return _thread is not None and _thread.is_alive()
