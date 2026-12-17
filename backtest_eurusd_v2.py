"""
EURUSD BACKTEST - READ-ONLY. Places NO orders and changes nothing.
Uses the price history that MetaTrader 5 already has on this PC.

Run from E:\\SuperAI (MT5 must be open and logged in):
    .venv\\Scripts\\python backtest_eurusd.py

How it avoids fooling itself:
  * The history is split in two. Settings are CHOSEN on the first 70% (in-sample).
  * The chosen settings are then judged on the last 30% (out-of-sample), which
    was NOT used to choose them. Only the out-of-sample result counts.
  * Only bars that were already closed are used, so no future prices are seen.
  * Commission and spread are included.
"""
import itertools

import MetaTrader5 as mt5
import numpy as np
import pandas as pd

SYMBOL = "EURUSD"
M15_BARS = 20000
LOT = 0.01
CONTRACT = 100000
COMM_PER_001 = 0.12     # commission per 0.01 lot per side, USD (check your statement)
SPREAD = 0.00010        # 1 pip
SPLIT = 0.70            # first 70% = in-sample, last 30% = out-of-sample
MIN_TRADES = 30         # ignore settings that trade too rarely to judge

GRID = {
    "min_score": [3, 4, 5],
    "sl_atr": [1.0, 1.5, 2.0],
    "tp_atr": [1.5, 2.5, 3.0],
}

TIMEFRAMES = [  # name, MT5 timeframe, bars, length in minutes
    ("M15", mt5.TIMEFRAME_M15, M15_BARS, 15),
    ("M30", mt5.TIMEFRAME_M30, M15_BARS // 2, 30),
    ("H1", mt5.TIMEFRAME_H1, M15_BARS // 4, 60),
    ("H4", mt5.TIMEFRAME_H4, M15_BARS // 16, 240),
    ("D1", mt5.TIMEFRAME_D1, 800, 1440),
]


def load(tf, n):
    rates = mt5.copy_rates_from_pos(SYMBOL, tf, 0, int(n))
    if rates is None or len(rates) == 0:
        raise SystemExit(f"No history for {SYMBOL} - open MT5 and make sure chart data is loaded.")
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df.set_index("time")


def trend_score(df):
    """Same 5 checks as tools/market.py trend(): each +1 or -1, total -5..+5."""
    c = df["close"]
    e20 = c.ewm(span=20, adjust=False).mean()
    e50 = c.ewm(span=50, adjust=False).mean()
    e200 = c.ewm(span=200, adjust=False).mean()
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = macd - macd.ewm(span=9, adjust=False).mean()
    up = lambda cond: cond.astype(int) * 2 - 1
    return (up(c > e50) + up(e20 > e50) + up(e50 > e200) + up(hist > 0)
            + up(e50 - e50.shift(5) > 0))


def aligned(score, minutes, index):
    """Score of the last CLOSED bar of a timeframe, lined up to each M15 bar."""
    s = score.copy()
    s.index = s.index + pd.Timedelta(minutes=minutes)
    s = s.sort_index()
    merged = s.reindex(s.index.union(index)).sort_index().ffill()
    return merged.reindex(index)


def simulate(arr, buy_ok, sell_ok, atr, sl_atr, tp_atr, start, end):
    """Returns a list of trade profits (USD) for bars in [start, end)."""
    o, h, l = arr["open"], arr["high"], arr["low"]
    cost = SPREAD * CONTRACT * LOT + COMM_PER_001 * (LOT / 0.01) * 2
    pnls, pos = [], None
    for i in range(start, end - 1):
        if pos is None:
            if np.isnan(atr[i]):
                continue
            if buy_ok[i]:
                side = "BUY"
            elif sell_ok[i]:
                side = "SELL"
            else:
                continue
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
        if hit_sl or hit_tp:              # both in one bar -> count the stop (cautious)
            exit_price = sl if hit_sl else tp
            move = (exit_price - entry) if side == "BUY" else (entry - exit_price)
            pnls.append(move * CONTRACT * LOT - cost)
            pos = None
    return pnls


def stats(pnls):
    if not pnls:
        return {"trades": 0, "win": 0.0, "net": 0.0, "pf": 0.0, "dd": 0.0}
    p = np.array(pnls)
    wins = p[p > 0]
    losses = p[p <= 0]
    gross_loss = -losses.sum()
    equity = np.cumsum(p)
    dd = (np.maximum.accumulate(equity) - equity).max()
    return {"trades": len(p), "win": len(wins) / len(p) * 100, "net": p.sum(),
            "pf": wins.sum() / gross_loss if gross_loss else float("inf"), "dd": dd}


def line(label, s):
    return (f"{label:<28} trades {s['trades']:>4} | win {s['win']:5.1f}% | "
            f"net {s['net']:9.2f} USD | profit factor {s['pf']:.2f} | max drawdown {s['dd']:.2f}")


def main():
    if not mt5.initialize():
        raise SystemExit("MT5 is not running. Open MT5 first.")
    try:
        m15 = load(mt5.TIMEFRAME_M15, M15_BARS)
        idx = m15.index
        scores = {}
        for name, tf, n, minutes in TIMEFRAMES:
            df = m15 if name == "M15" else load(tf, n)
            scores[name] = aligned(trend_score(df), minutes, idx)
        all_scores = pd.concat(scores.values(), axis=1)
        all_scores.columns = list(scores.keys())

        prev_close = m15["close"].shift(1)
        tr = pd.concat([m15["high"] - m15["low"],
                        (m15["high"] - prev_close).abs(),
                        (m15["low"] - prev_close).abs()], axis=1).max(axis=1)
        atr = tr.ewm(alpha=1 / 14, adjust=False).mean().values
        arr = {k: m15[k].values for k in ("open", "high", "low")}

        n = len(m15)
        cut = int(n * SPLIT)
        results = []
        for m, sl, tp in itertools.product(GRID["min_score"], GRID["sl_atr"], GRID["tp_atr"]):
            buy_ok = (all_scores >= m).all(axis=1).values
            sell_ok = (all_scores <= -m).all(axis=1).values
            ins = stats(simulate(arr, buy_ok, sell_ok, atr, sl, tp, 0, cut))
            oos = stats(simulate(arr, buy_ok, sell_ok, atr, sl, tp, cut, n))
            results.append(((m, sl, tp), ins, oos))

        eligible = [r for r in results if r[1]["trades"] >= MIN_TRADES]
        if not eligible:
            print("No settings produced enough trades in the first 70% of history.")
            return
        best = max(eligible, key=lambda r: r[1]["net"])
        (m, sl, tp), ins, oos = best

        print(f"EURUSD backtest on {n} M15 bars (about {n // 96} days), {LOT} lot")
        print(f"In-sample (first {SPLIT:.0%}) used to choose settings; out-of-sample (last {1 - SPLIT:.0%}) is the test.\n")
        print("Best settings chosen in-sample: "
              f"min score {m}, stop {sl} ATR, target {tp} ATR")
        print(line("In-sample (chosen on this)", ins))
        print(line("OUT-OF-SAMPLE (the real test)", oos))
        print("\nAll settings tried, out-of-sample net (for comparison):")
        for (mm, s1, t1), i2, o2 in sorted(results, key=lambda r: -r[2]["net"]):
            print(f"  min {mm} | stop {s1} | target {t1} -> out-of-sample net {o2['net']:9.2f} USD "
                  f"({o2['trades']} trades, win {o2['win']:.0f}%)")
        print("\nPaste this whole output to me. A pass needs a positive OUT-OF-SAMPLE result.")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
