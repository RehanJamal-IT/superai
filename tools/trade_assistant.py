"""
Trading ASSISTANT for SuperAI - READ-ONLY.

It never places, changes or closes any order. It only reads prices and news
and tells you, before YOU trade:
  * market mood  - TRENDING / RANGING / MESSY (ADX on H1) and the trend on H4, H1, M15
  * news warning - high-impact news for the symbol's currencies in the next hours
  * trade check  - loss if the stop is hit, profit if the target is hit, commission,
                   risk % of balance, reward:risk, and whether the trade goes
                   AGAINST the bigger trend (the mistake that caused the old losses)
Verdict: OK / CAUTION / AVOID with the reasons.

config.json (optional):
  "assistant_commission_per_001_side": 0.12   commission per 0.01 lot per side, forex pairs (USD)
  "assistant_commission_other": 0.0           same for indices / metals (e.g. NAS100)
  "assistant_max_risk_pct": 1.0               above this = CAUTION, above 2x this = AVOID
"""
import time

import numpy as np

from core.config import config
from tools import market as M
from tools.registry import tool

FOREX_CCY = {"EUR", "USD", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}
TREND_ADX, RANGE_ADX = 25, 18
NO_ORDERS = "(SuperAI did NOT place any trade. You decide and place it yourself.)"


def _cfg(key, default):
    v = config.get(key)
    return default if v is None else v


def _is_forex(key):
    return len(key) == 6 and key[:3] in FOREX_CCY and key[3:] in FOREX_CCY


def _adx(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    up, down = h.diff(), -l.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    import pandas as pd
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    a = 1 / n
    atr = tr.ewm(alpha=a, adjust=False).mean()
    pdi = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=a, adjust=False).mean() / atr
    mdi = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=a, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return float(dx.ewm(alpha=a, adjust=False).mean().iloc[-1]), float(atr.iloc[-1])


def mood(symbol):
    """dict: mood, adx, atr_h1, trends {H4,H1,M15: (label, score)}, source."""
    key = M._key(symbol)
    h1, src = M.get_bars(key, "H1", 400)
    adx, atr = _adx(h1)
    trends = {}
    for tf in ("H4", "H1", "M15"):
        try:
            df, _ = M.get_bars(key, tf, 400)
            label, score, _ = M.trend(df)
            trends[tf] = (label, int(score))
        except Exception:
            trends[tf] = ("unknown", 0)
    m = "TRENDING" if adx >= TREND_ADX else "RANGING" if adx <= RANGE_ADX else "MESSY"
    return {"key": key, "mood": m, "adx": adx, "atr_h1": atr, "trends": trends, "source": src}


def _currencies(key):
    info = M.symbols().get(key, {})
    if info.get("ccy"):
        return info["ccy"]
    if _is_forex(key):
        return [key[:3], key[3:]]
    return ["USD"]


def news_ahead(symbol, hours=4):
    """List of (minutes_from_now, currency, title) for HIGH-impact events."""
    key = M._key(symbol)
    try:
        M._ensure_data(news=False, cal=True)
    except Exception:
        pass
    now = time.time()
    out = []
    try:
        for title, ccy, t, im, fc, prev in M._events(hours_back=0.25, hours_fwd=hours,
                                                      impact=("High",), ccys=_currencies(key)):
            out.append((int((t - now) / 60), ccy, title))
    except Exception:
        pass
    return out


def _money_per_price(key, lot, price):
    """USD gained/lost when the price moves by 1.0 for this lot size."""
    mt5 = M._mt5()
    name = M._mt5_name(key) if mt5 else None
    if name:
        si = mt5.symbol_info(name)
        if si and si.trade_tick_size and si.trade_tick_value:
            return si.trade_tick_value / si.trade_tick_size * lot, "MT5 contract data"
    if _is_forex(key) and key.endswith("USD"):
        return 100000 * lot, "standard forex contract"
    if _is_forex(key) and key.startswith("USD"):
        return 100000 * lot / price, "standard forex contract"
    return None, "unknown contract size (open MT5)"


def _balance():
    mt5 = M._mt5()
    try:
        a = mt5.account_info() if mt5 else None
        return (a.balance, a.currency) if a else (None, "USD")
    except Exception:
        return None, "USD"


def _mood_lines(md):
    t = md["trends"]
    return [f"{md['key']}: mood {md['mood']} (trend strength ADX {md['adx']:.0f}; "
            f"trending >= {TREND_ADX}, ranging <= {RANGE_ADX})",
            "   trend  H4 " + t["H4"][0] + f" ({t['H4'][1]:+d})"
            + " | H1 " + t["H1"][0] + f" ({t['H1'][1]:+d})"
            + " | M15 " + t["M15"][0] + f" ({t['M15'][1]:+d})"]


def _mood_advice(md):
    t = md["trends"]
    h4, h1 = t["H4"][1], t["H1"][1]
    if md["mood"] == "MESSY":
        return "   advice: messy market - signals are unreliable, waiting is usually better."
    if md["mood"] == "TRENDING":
        if h4 >= 2 and h1 >= 2:
            return "   advice: trending UP - avoid SELLING against it; buy only on a dip, with a stop."
        if h4 <= -2 and h1 <= -2:
            return "   advice: trending DOWN - avoid BUYING against it; sell only on a bounce, with a stop."
        return "   advice: strong move but H4 and H1 disagree - wait until they agree."
    return "   advice: ranging - price tends to bounce between levels; breakouts often fail."


@tool("Trading ASSISTANT: market MOOD now (TRENDING / RANGING / MESSY), trend on H4/H1/M15 and upcoming "
      "high-impact news, for one or more symbols. Read-only - places no orders.",
      {"symbols": ("string", "comma list, e.g. EURUSD,NAS100")})
def market_mood(symbols="EURUSD,NAS100"):
    lines = []
    for s in [x.strip() for x in (symbols or "").split(",") if x.strip()]:
        try:
            md = mood(s)
        except Exception as e:
            lines.append(f"{s}: could not read prices ({e}). Is MT5 open?")
            continue
        lines += _mood_lines(md)
        lines.append(_mood_advice(md))
        ev = news_ahead(md["key"], hours=4)
        if ev:
            lines.append("   NEWS: " + "; ".join(f"{c} {t} ({'in ' + str(m) + ' min' if m >= 0 else 'just now'})"
                                                  for m, c, t in ev[:3]))
        else:
            lines.append("   news: no high-impact news in the next 4 hours")
        lines.append(f"   data: {md['source']}")
        lines.append("")
    lines.append(NO_ORDERS)
    return "\n".join(lines)


@tool("Trading ASSISTANT: CHECK a trade idea BEFORE you place it. Shows loss if stop is hit, profit if target "
      "is hit, commission, risk % of balance, reward:risk, trend and news warnings, and a verdict "
      "OK / CAUTION / AVOID. Read-only - it never places the trade.",
      {"symbol": ("string", "e.g. EURUSD or NAS100"),
       "side": ("string", "BUY or SELL"),
       "lot": ("number", "lot size, e.g. 0.01"),
       "stop": ("number", "stop-loss price"),
       "target": ("number", "take-profit price"),
       "entry": ("number", "entry price; 0 = current live price")},
      required=["symbol", "side", "lot", "stop", "target"])
def trade_check(symbol, side, lot, stop, target, entry=0):
    key = M._key(symbol)
    side = (side or "").strip().upper()
    lot, stop, target, entry = float(lot), float(stop), float(target), float(entry or 0)
    if side not in ("BUY", "SELL"):
        return "Side must be BUY or SELL."
    tick = M.get_tick(key)
    if not entry:
        entry = (tick["ask"] if side == "BUY" else tick["bid"]) or tick["last"]
    red, yellow, lines = [], [], []

    if side == "BUY" and not (stop < entry < target):
        return f"For a BUY the stop must be BELOW {entry} and the target ABOVE it. Check the prices."
    if side == "SELL" and not (target < entry < stop):
        return f"For a SELL the stop must be ABOVE {entry} and the target BELOW it. Check the prices."

    per_price, how = _money_per_price(key, lot, entry)
    if per_price is None:
        return f"Cannot work out money per move for {key}: {how}."
    risk_d, reward_d = abs(entry - stop), abs(target - entry)
    if _is_forex(key):
        comm = float(_cfg("assistant_commission_per_001_side", 0.12)) * (lot / 0.01) * 2
    else:
        comm = float(_cfg("assistant_commission_other", 0.0)) * (lot / 0.01) * 2
    loss = risk_d * per_price + comm
    profit = reward_d * per_price - comm
    rr = reward_d / risk_d if risk_d else 0

    lines.append(f"TRADE CHECK  {side} {lot} lot {key} @ {entry}  stop {stop}  target {target}")
    lines.append(f"   if stop hit  : -{loss:.2f} USD (includes commission {comm:.2f})")
    lines.append(f"   if target hit: +{profit:.2f} USD (after commission)")
    lines.append(f"   reward:risk  : {rr:.2f}  ({how})")
    if rr < 1.0:
        red.append(f"reward:risk {rr:.2f} - you risk more than you can win")
    elif rr < 1.5:
        yellow.append(f"reward:risk {rr:.2f} is low (1.5 or more is safer)")
    if comm and profit > 0 and comm > 0.3 * (profit + comm):
        yellow.append(f"commission {comm:.2f} eats more than 30% of the profit - target too small")

    bal, ccy = _balance()
    max_risk = float(_cfg("assistant_max_risk_pct", 1.0))
    if bal:
        pct = loss / bal * 100
        lines.append(f"   risk         : {pct:.2f}% of balance {bal:.2f} {ccy}")
        if pct > 2 * max_risk:
            red.append(f"risk {pct:.2f}% of balance is too big (limit {max_risk}%)")
        elif pct > max_risk:
            yellow.append(f"risk {pct:.2f}% is above your {max_risk}% limit")
    else:
        lines.append("   risk         : balance unknown (MT5 not connected)")

    try:
        md = mood(key)
        lines += _mood_lines(md)
        h4, h1 = md["trends"]["H4"][1], md["trends"]["H1"][1]
        against = (side == "SELL" and h4 >= 2 and h1 >= 2) or (side == "BUY" and h4 <= -2 and h1 <= -2)
        if against and md["mood"] == "TRENDING":
            red.append(f"{side} AGAINST a strong {'UP' if side == 'SELL' else 'DOWN'} trend on H4 and H1")
        elif against:
            yellow.append(f"{side} against the H4 and H1 trend")
        if md["mood"] == "MESSY":
            yellow.append("market is MESSY - signals are unreliable")
        if risk_d < 0.5 * md["atr_h1"]:
            yellow.append("stop is very tight (less than half a normal H1 candle) - easy to get stopped out")
    except Exception as e:
        yellow.append(f"could not read the trend ({e})")

    if tick.get("bid") and tick.get("ask"):
        spread = tick["ask"] - tick["bid"]
        if spread > 0.2 * risk_d:
            yellow.append("spread is more than 20% of your stop distance")

    for m, c, t in news_ahead(key, hours=2):
        if m <= 15:
            red.append(f"high-impact {c} news now/very soon: {t}")
        elif m <= 60:
            yellow.append(f"high-impact {c} news in {m} min: {t}")

    verdict = "AVOID" if red else "CAUTION" if yellow else "OK"
    lines.append(f"VERDICT: {verdict}")
    for r in red:
        lines.append(f"   [AVOID]   {r}")
    for y in yellow:
        lines.append(f"   [CAUTION] {y}")
    if verdict == "OK":
        lines.append("   no warnings - still only risk money you can afford to lose")
    lines.append(NO_ORDERS)
    return "\n".join(lines)
