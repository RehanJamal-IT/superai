"""
MARKET-MOOD (REGIME) BACKTEST - READ-ONLY. Places NO orders and changes nothing.

Run from E:\\SuperAI (MT5 open and logged in):
    .venv\\Scripts\\python backtest_regime.py

The bot first reads the market mood with ADX (trend strength), then acts:
  TRENDING (ADX >= 25): trade WITH the trend - buy a pullback in an uptrend
                        (RSI < 40, price above EMA50), sell a bounce in a downtrend.
  RANGING  (ADX <= 18): trade the range - buy when RSI < 30, sell when RSI > 70.
  MESSY    (in between): no trade.
All settings are fixed in advance (no tuning). Tested on M30 and H1, EURUSD.
A mode passes only if BOTH the first 70% and the last 30% of history are positive,
with at least 20 trades in each (fewer is too little to judge).
"""
import MetaTrader5 as mt5
import numpy as np
import pandas as pd

SYMBOL = "EURUSD"
DAYS = 400
LOT = 0.01
CONTRACT = 100000
COMM_PER_001 = 0.12
SPREAD = 0.00010
SPLIT = 0.70
COST = SPREAD * CONTRACT * LOT + COMM_PER_001 * (LOT / 0.01) * 2
TREND_ADX, RANGE_ADX = 25, 18
TFS = [("M30", mt5.TIMEFRAME_M30, 30), ("H1", mt5.TIMEFRAME_H1, 60)]


def load(tf, n):
    rates = mt5.copy_rates_from_pos(SYMBOL, tf, 0, int(n))
    if rates is None or len(rates) == 0:
        raise SystemExit(f"No history for {SYMBOL} - open MT5 and load the chart data.")
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df.set_index("time")


def rsi(close, n=14):
    d = close.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + gain / loss.replace(0, np.nan))


def atr_adx(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    prev = c.shift(1)
    tr = pd.concat([h - l, (h - prev).abs(), (l - prev).abs()], axis=1).max(axis=1)
    up, down = h.diff(), -l.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    a = 1 / n
    atr = tr.ewm(alpha=a, adjust=False).mean()
    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=a, adjust=False).mean() / atr
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=a, adjust=False).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return atr, dx.ewm(alpha=a, adjust=False).mean()


def simulate(df, atr, buy, sell, sl_atr, tp_atr, start, end):
    o, h, l = df["open"].values, df["high"].values, df["low"].values
    pnls, pos = [], None
    for i in range(start, end - 1):
        if pos is None:
            if np.isnan(atr[i]) or not (buy[i] or sell[i]):
                continue
            side = "BUY" if buy[i] else "SELL"
            entry, a = o[i + 1], atr[i]
            sl = entry - sl_atr * a if side == "BUY" else entry + sl_atr * a
            tp = entry + tp_atr * a if side == "BUY" else entry - tp_atr * a
            pos = (side, entry, sl, tp)
            continue
        side, entry, sl, tp = pos
        hit_sl = l[i] <= sl if side == "BUY" else h[i] >= sl
        hit_tp = h[i] >= tp if side == "BUY" else l[i] <= tp
        if hit_sl or hit_tp:                # both in one bar -> count the stop
            exit_price = sl if hit_sl else tp
            move = (exit_price - entry) if side == "BUY" else (entry - exit_price)
            pnls.append(move * CONTRACT * LOT - COST)
            pos = None
    return pnls


def stats(pnls):
    if not pnls:
        return "trades    0", 0.0
    p = np.array(pnls)
    wins, losses = p[p > 0], p[p <= 0]
    gl = -losses.sum()
    eq = np.cumsum(p)
    dd = (np.maximum.accumulate(eq) - eq).max()
    pf = wins.sum() / gl if gl else float("inf")
    gross = p.sum() + COST * len(p)
    return (f"trades {len(p):>4} | win {len(wins) / len(p) * 100:5.1f}% | net {p.sum():8.2f} USD"
            f" | before costs {gross:8.2f} | PF {pf:.2f} | max DD {dd:.2f}"), p.sum()


def run(label, tf, minutes):
    df = load(tf, DAYS * 1440 // minutes)
    c = df["close"]
    atr, adx = atr_adx(df)
    r = rsi(c)
    ema50 = c.ewm(span=50, adjust=False).mean()
    trending, ranging = adx >= TREND_ADX, adx <= RANGE_ADX
    modes = {
        "TRENDING (follow trend)": (trending & (c > ema50) & (r < 40),
                                    trending & (c < ema50) & (r > 60), 1.5, 3.0),
        "RANGING (buy low/sell high)": (ranging & (r < 30), ranging & (r > 70), 1.5, 1.5),
    }
    n = len(df)
    cut = int(n * SPLIT)
    mood = pd.Series(np.where(trending, "trending", np.where(ranging, "ranging", "messy")))
    share = mood.value_counts(normalize=True) * 100
    print(f"===== {label}: {n} bars (about {n * minutes // 1440} days) =====")
    print("   market mood split: " + ", ".join(f"{k} {v:.0f}%" for k, v in share.items()))
    passed, combined_first, combined_last = [], [], []
    for name, (buy, sell, sl, tp) in modes.items():
        b, s = buy.fillna(False).values, sell.fillna(False).values
        f_p = simulate(df, atr.values, b, s, sl, tp, 0, cut)
        l_p = simulate(df, atr.values, b, s, sl, tp, cut, n)
        combined_first += f_p
        combined_last += l_p
        first, last = stats(f_p), stats(l_p)
        ok = first[1] > 0 and last[1] > 0 and len(f_p) >= 20 and len(l_p) >= 20
        print(f"{name}  (stop {sl} ATR, target {tp} ATR)")
        print(f"   first 70%: {first[0]}")
        print(f"   last 30% : {last[0]}")
        print(f"   result   : {'PASS - worth a demo test' if ok else 'FAIL'}")
        if ok:
            passed.append(f"{label} {name}")
    print("BOTH MOODS TOGETHER (the full bot)")
    print(f"   first 70%: {stats(combined_first)[0]}")
    print(f"   last 30% : {stats(combined_last)[0]}\n")
    return passed


def main():
    if not mt5.initialize():
        raise SystemExit("MT5 is not running. Open MT5 first.")
    try:
        print(f"EURUSD market-mood test, {LOT} lot, cost per trade {COST:.2f} USD\n")
        passed = []
        for label, tf, minutes in TFS:
            passed += run(label, tf, minutes)
        print("Passed:", ", ".join(passed) if passed else "none")
        print("Paste this whole output to me. A pass is a reason for a DEMO test, not real money.")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
