"""
STRATEGY SEARCH - READ-ONLY. Places NO orders and changes nothing.

Run from E:\\SuperAI (MT5 open and logged in):
    .venv\\Scripts\\python strategy_search.py
Takes about 1-3 minutes.

How it avoids finding a "winner" by luck:
  1. SEARCH: tries 135 rule combinations on 6 pairs (H1), using ONLY the
     older 60% of history. Picks the 5 with the best total result (at least 100 trades).
  2. HOLDOUT: tests those 5 on the newest 40% of history, which the search
     never saw. Only this part counts.
  3. LUCK CHECK: also runs 135 RANDOM strategies (entries by coin toss).
     If our best is not clearly better than the best random one, it is luck.
A strategy PASSES only if, in the holdout: total net > 0, at least 4 of 6
pairs are positive, and it made at least 100 trades.
"""
import itertools

import MetaTrader5 as mt5
import numpy as np
import pandas as pd

SYMBOLS = ["EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCHF", "USDCAD"]
DAYS = 1000
LOT = 0.01
CONTRACT = 100000
COMM_PER_001 = 0.12
SPREAD = 0.00010
SPLIT = 0.60
COST = SPREAD * CONTRACT * LOT + COMM_PER_001 * (LOT / 0.01) * 2
SL_GRID = [1.0, 1.5, 2.0]
TP_GRID = [1.0, 2.0, 3.0]
SEED = 7


def load(symbol, tf, n):
    mt5.symbol_select(symbol, True)
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, int(n))
    if rates is None or len(rates) == 0:
        return None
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
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    a = 1 / n
    atr = tr.ewm(alpha=a, adjust=False).mean()
    pdi = 100 * plus_dm.ewm(alpha=a, adjust=False).mean() / atr
    mdi = 100 * minus_dm.ewm(alpha=a, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return atr, dx.ewm(alpha=a, adjust=False).mean()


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
    s.index = s.index + pd.Timedelta(minutes=minutes)
    merged = s.reindex(s.index.union(index)).sort_index().ffill()
    return merged.reindex(index)


def signals(df, h4):
    """All entry rules. Each returns (buy, sell) boolean arrays."""
    c = df["close"]
    _, adx = atr_adx(df)
    r = rsi(c)
    out = {}
    for f, s in [(10, 50), (20, 100), (50, 200)]:
        ef, es = c.ewm(span=f, adjust=False).mean(), c.ewm(span=s, adjust=False).mean()
        above = ef > es
        out[f"EMA cross {f}/{s}"] = (above & ~above.shift(1, fill_value=False),
                                      ~above & above.shift(1, fill_value=False))
    for n in [24, 48, 120]:
        hi = df["high"].shift(1).rolling(n).max()
        lo = df["low"].shift(1).rolling(n).min()
        out[f"Breakout {n} bars"] = (c > hi, c < lo)
    for lo_, hi_ in [(30, 70), (25, 75), (20, 80)]:
        out[f"RSI reversion {lo_}/{hi_}"] = (r < lo_, r > hi_)
        out[f"RSI reversion {lo_}/{hi_} + ADX<=20"] = ((r < lo_) & (adx <= 20), (r > hi_) & (adx <= 20))
    for t in [35, 40, 45]:
        out[f"Pullback H4 trend, RSI {t}"] = ((h4 >= 3) & (r < t), (h4 <= -3) & (r > 100 - t))
    return {k: (b.fillna(False).values, s.fillna(False).values) for k, (b, s) in out.items()}


def simulate(d, buy, sell, sl_atr, tp_atr):
    """Returns list of (entry_index, pnl_usd)."""
    o, h, l, atr, usd_base = d["o"], d["h"], d["l"], d["atr"], d["usd_base"]
    trades, pos = [], None
    for i in range(len(o) - 1):
        if pos is None:
            if not (buy[i] or sell[i]) or np.isnan(atr[i]):
                continue
            side = 1 if buy[i] else -1
            entry, a = o[i + 1], atr[i]
            pos = (side, entry, entry - side * sl_atr * a, entry + side * tp_atr * a, i)
            continue
        side, entry, sl, tp, ei = pos
        hit_sl = (l[i] <= sl) if side == 1 else (h[i] >= sl)
        hit_tp = (h[i] >= tp) if side == 1 else (l[i] <= tp)
        if hit_sl or hit_tp:                       # both in one bar -> count the stop
            px = sl if hit_sl else tp
            gross = side * (px - entry) * CONTRACT * LOT
            if usd_base:                           # USDCHF / USDCAD: convert to USD
                gross /= px
            trades.append((ei, gross - COST))
            pos = None
    return trades


def split(trades, cut):
    a = [p for i, p in trades if i < cut]
    b = [p for i, p in trades if i >= cut]
    return a, b


def summary(pnls):
    if not pnls:
        return "trades    0"
    p = np.array(pnls)
    w = p[p > 0]
    gl = -p[p <= 0].sum()
    pf = w.sum() / gl if gl else float("inf")
    return (f"trades {len(p):>4} | win {len(w) / len(p) * 100:5.1f}% | net {p.sum():8.2f} USD"
            f" | before costs {p.sum() + COST * len(p):8.2f} | PF {pf:.2f}")


def main():
    if not mt5.initialize():
        raise SystemExit("MT5 is not running. Open MT5 first.")
    try:
        data = {}
        for sym in SYMBOLS:
            df = load(sym, mt5.TIMEFRAME_H1, DAYS * 24)
            h4df = load(sym, mt5.TIMEFRAME_H4, DAYS * 6 + 300)
            if df is None or h4df is None:
                print(f"{sym}: no history in MT5 (open its H1 chart once) - skipped")
                continue
            atr, _ = atr_adx(df)
            h4 = aligned(trend_score(h4df), 240, df.index)
            data[sym] = {"o": df["open"].values, "h": df["high"].values, "l": df["low"].values,
                         "atr": atr.values, "usd_base": sym.startswith("USD"),
                         "cut": int(len(df) * SPLIT), "sig": signals(df, h4),
                         "days": len(df) // 24}
        if not data:
            raise SystemExit("No pair had history.")
        names = list(next(iter(data.values()))["sig"].keys())
        combos = list(itertools.product(names, SL_GRID, TP_GRID))
        days = min(d["days"] for d in data.values())
        print(f"Searching {len(combos)} combinations on {len(data)} pairs, H1, about {days} days each")
        print(f"Search = older {SPLIT:.0%}, holdout = newest {1 - SPLIT:.0%}. Cost per trade {COST:.2f} USD\n")

        results = []
        for name, sl, tp in combos:
            per_pair = {}
            for sym, d in data.items():
                b, s = d["sig"][name]
                per_pair[sym] = split(simulate(d, b, s, sl, tp), d["cut"])
            search_net = sum(sum(a) for a, _ in per_pair.values())
            search_trades = sum(len(a) for a, _ in per_pair.values())
            if search_trades >= 100:              # too few trades can't be judged
                results.append((search_net, name, sl, tp, per_pair))

        # luck check: random entries with a similar number of signals
        rng = np.random.default_rng(SEED)
        rand_best = -1e9
        for _ in range(len(combos)):
            sl, tp = rng.choice(SL_GRID), rng.choice(TP_GRID)
            prob = rng.uniform(0.002, 0.05)
            net, cnt = 0.0, 0
            for sym, d in data.items():
                n = len(d["o"])
                coin = rng.random(n) < prob
                side = rng.random(n) < 0.5
                a, _ = split(simulate(d, coin & side, coin & ~side, sl, tp), d["cut"])
                net += sum(a)
                cnt += len(a)
            if cnt >= 100:
                rand_best = max(rand_best, net)

        if not results:
            raise SystemExit("No rule made at least 100 trades in the search period.")
        results.sort(key=lambda r: -r[0])
        print("TOP 5 from the search period (older history):")
        for net, name, sl, tp, _ in results[:5]:
            print(f"   {name:<36} stop {sl} target {tp} -> search net {net:8.2f} USD")
        print(f"   Best of {len(combos)} RANDOM strategies       -> search net {rand_best:8.2f} USD")
        if results[0][0] <= rand_best:
            print("   -> Our best is NOT better than random. The search found luck, not an edge.")
        print("\nHOLDOUT (newest history, never used in the search) - this is the real test:")
        passed = []
        for net, name, sl, tp, per_pair in results[:5]:
            hold = [p for _, b in per_pair.values() for p in b]
            pos_pairs = sum(1 for _, b in per_pair.values() if sum(b) > 0)
            ok = sum(hold) > 0 and pos_pairs >= 4 and len(hold) >= 100
            print(f"{name}  stop {sl} target {tp}")
            print(f"   all pairs : {summary(hold)}")
            print("   per pair  : " + ", ".join(f"{s} {sum(b):+.2f}" for s, (_, b) in per_pair.items()))
            print(f"   positive pairs {pos_pairs} of {len(per_pair)} -> {'PASS - worth a demo test' if ok else 'FAIL'}\n")
            if ok:
                passed.append(f"{name} stop {sl} target {tp}")
        print("Passed:", "; ".join(passed) if passed else "none")
        print("Paste this whole output to me. A pass is a reason for a DEMO test, not real money.")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
