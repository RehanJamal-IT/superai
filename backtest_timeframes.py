"""
STRATEGY COMPARISON BACKTEST - READ-ONLY. Places NO orders and changes nothing.

Run from E:\\SuperAI (MT5 open and logged in):
    .venv\\Scripts\\python backtest_timeframes.py

Runs the same three ideas on M5, M15 and M30.

Tests three DIFFERENT ideas on EURUSD M15, each with FIXED settings chosen
in advance (no tuning, so the result can't be fitted to the past):
  A. Breakout  - buy a close above the last day's high, sell below its low,
                 only 07:00-16:00 server time (London/New York hours).
  B. Pullback  - H4 trend up and M15 RSI dips below 35 -> buy;
                 H4 trend down and M15 RSI rises above 65 -> sell.
  C. Reversion - M15 RSI below 25 -> buy, above 75 -> sell (no trend filter).
Results are shown for the first 70% and the last 30% of history separately.
A strategy only passes if BOTH halves are positive.
"""
import MetaTrader5 as mt5
import numpy as np
import pandas as pd

SYMBOL = "EURUSD"
DAYS = 208
TFS = [("M5", mt5.TIMEFRAME_M5, 5), ("M15", mt5.TIMEFRAME_M15, 15), ("M30", mt5.TIMEFRAME_M30, 30)]
LOT = 0.01
CONTRACT = 100000
COMM_PER_001 = 0.12   # commission per 0.01 lot per side, USD
SPREAD = 0.00010      # 1 pip
SPLIT = 0.70


def load(tf, n):
    rates = mt5.copy_rates_from_pos(SYMBOL, tf, 0, int(n))
    if rates is None or len(rates) == 0:
        raise SystemExit(f"No history for {SYMBOL} - open MT5 and load the chart data.")
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df.set_index("time")


def trend_score(df):
    c = df["close"]
    e20 = c.ewm(span=20, adjust=False).mean()
    e50 = c.ewm(span=50, adjust=False).mean()
    e200 = c.ewm(span=200, adjust=False).mean()
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = macd - macd.ewm(span=9, adjust=False).mean()
    up = lambda cond: cond.astype(int) * 2 - 1
    return (up(c > e50) + up(e20 > e50) + up(e50 > e200) + up(hist > 0)
            + up(e50 - e50.shift(5) > 0))


def aligned(series, minutes, index):
    s = series.copy()
    s.index = s.index + pd.Timedelta(minutes=minutes)   # value known only after bar closes
    merged = s.reindex(s.index.union(index)).sort_index().ffill()
    return merged.reindex(index)


def rsi(close, n=14):
    d = close.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + gain / loss.replace(0, np.nan))


def simulate(m15, atr, buy_ok, sell_ok, sl_atr, tp_atr, start, end):
    o, h, l = m15["open"].values, m15["high"].values, m15["low"].values
    cost = SPREAD * CONTRACT * LOT + COMM_PER_001 * (LOT / 0.01) * 2
    pnls, pos = [], None
    for i in range(start, end - 1):
        if pos is None:
            if np.isnan(atr[i]) or not (buy_ok[i] or sell_ok[i]):
                continue
            side = "BUY" if buy_ok[i] else "SELL"
            entry, a = o[i + 1], atr[i]
            if side == "BUY":
                pos = (side, entry, entry - sl_atr * a, entry + tp_atr * a)
            else:
                pos = (side, entry, entry + sl_atr * a, entry - tp_atr * a)
            continue
        side, entry, sl, tp = pos
        if side == "BUY":
            hit_sl, hit_tp = l[i] <= sl, h[i] >= tp
        else:
            hit_sl, hit_tp = h[i] >= sl, l[i] <= tp
        if hit_sl or hit_tp:                # both in one bar -> count the stop
            exit_price = sl if hit_sl else tp
            move = (exit_price - entry) if side == "BUY" else (entry - exit_price)
            pnls.append(move * CONTRACT * LOT - cost)
            pos = None
    return pnls


COST = SPREAD * CONTRACT * LOT + COMM_PER_001 * (LOT / 0.01) * 2


def stats(pnls):
    if not pnls:
        return "trades    0"
    p = np.array(pnls)
    gross = p.sum() + COST * len(p)
    wins, losses = p[p > 0], p[p <= 0]
    gl = -losses.sum()
    eq = np.cumsum(p)
    dd = (np.maximum.accumulate(eq) - eq).max()
    pf = wins.sum() / gl if gl else float("inf")
    return (f"trades {len(p):>4} | win {len(wins) / len(p) * 100:5.1f}% | net {p.sum():8.2f} USD"
            f" | before costs {gross:8.2f} | PF {pf:.2f} | max DD {dd:.2f}"), p.sum()


def run_tf(label, tf, minutes):
    bars_per_day = 1440 // minutes
    m15 = load(tf, DAYS * bars_per_day)
    idx = m15.index
    c = m15["close"]
    prev = c.shift(1)
    tr = pd.concat([m15["high"] - m15["low"], (m15["high"] - prev).abs(),
                    (m15["low"] - prev).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean().values
    h4 = aligned(trend_score(load(mt5.TIMEFRAME_H4, DAYS * 6 + 300)), 240, idx)
    r = rsi(c)
    hour = idx.hour
    day_high = m15["high"].shift(1).rolling(bars_per_day).max()
    day_low = m15["low"].shift(1).rolling(bars_per_day).min()
    session = (hour >= 7) & (hour < 16)
    strategies = {
        "A. Breakout": ((c > day_high) & session, (c < day_low) & session, 1.5, 3.0),
        "B. Pullback in trend": ((h4 >= 3) & (r < 35), (h4 <= -3) & (r > 65), 1.5, 2.0),
        "C. RSI reversion": (r < 25, r > 75, 2.0, 1.5),
    }
    n = len(m15)
    cut = int(n * SPLIT)
    print(f"===== {label}: {n} bars (about {n // bars_per_day} days) =====")
    passed = []
    for name, (buy, sell, sl, tp) in strategies.items():
        b, s_ = buy.fillna(False).values, sell.fillna(False).values
        first = stats(simulate(m15, atr, b, s_, sl, tp, 0, cut))
        last = stats(simulate(m15, atr, b, s_, sl, tp, cut, n))
        print(f"{name}  (stop {sl} ATR, target {tp} ATR)")
        print(f"   first 70%: {first[0] if isinstance(first, tuple) else first}")
        print(f"   last 30% : {last[0] if isinstance(last, tuple) else last}")
        ok = (isinstance(first, tuple) and isinstance(last, tuple)
              and first[1] > 0 and last[1] > 0)
        print(f"   result   : {'PASS - worth a demo test' if ok else 'FAIL'}")
        if ok:
            passed.append(f"{label} {name}")
    print()
    return passed


def main():
    if not mt5.initialize():
        raise SystemExit("MT5 is not running. Open MT5 first.")
    try:
        print(f"EURUSD strategy comparison, {LOT} lot, cost per trade {COST:.2f} USD (commission + spread)\n")
        passed = []
        for label, tf, minutes in TFS:
            passed += run_tf(label, tf, minutes)
        print("Passed:", ", ".join(passed) if passed else "none")
        print("Paste this whole output to me. A pass is a reason for a DEMO test, not real money.")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
