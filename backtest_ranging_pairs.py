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
Tests the RANGING rule on 6 pairs. A pair passes only if BOTH the first 70% and the last 30% of history are positive,
with at least 20 trades in each (fewer is too little to judge).
"""
import MetaTrader5 as mt5
import numpy as np
import pandas as pd

SYMBOLS = ["EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCHF", "USDCAD"]
DAYS = 1000   # more history -> more trades; MT5 gives what it has
LOT = 0.01
CONTRACT = 100000
COMM_PER_001 = 0.12
SPREAD = 0.00010
SPLIT = 0.70
COST = SPREAD * CONTRACT * LOT + COMM_PER_001 * (LOT / 0.01) * 2
TREND_ADX, RANGE_ADX = 25, 18
TF = ("H1", mt5.TIMEFRAME_H1, 60)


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


def pip_value_ok(symbol):
    # profit formula assumes the price is quoted in USD (EURUSD, GBPUSD...).
    # For USDCHF/USDCAD convert using the price so results stay in USD.
    return symbol.endswith("USD")


def run(symbol):
    label, tf, minutes = TF
    df = load(symbol, tf, DAYS * 1440 // minutes)
    if df is None:
        print(f"===== {symbol}: no history in MT5 (open its chart once), skipped =====\n")
        return None
    c = df["close"]
    atr, adx = atr_adx(df)
    r = rsi(c)
    ranging = adx <= RANGE_ADX
    b = (ranging & (r < 30)).fillna(False).values
    s = (ranging & (r > 70)).fillna(False).values
    n = len(df)
    cut = int(n * SPLIT)
    f_p = simulate(df, atr.values, b, s, 1.5, 1.5, 0, cut)
    l_p = simulate(df, atr.values, b, s, 1.5, 1.5, cut, n)
    if not pip_value_ok(symbol):          # USDxxx: convert profit to USD at exit-ish price
        px = float(c.iloc[-1])
        f_p = [(p + COST) / px - COST for p in f_p]
        l_p = [(p + COST) / px - COST for p in l_p]
    first, last = stats(f_p), stats(l_p)
    ok = first[1] > 0 and last[1] > 0 and len(f_p) >= 20 and len(l_p) >= 20
    print(f"===== {symbol} H1: {n} bars (about {n * minutes // 1440} days) =====")
    print(f"   first 70%: {first[0]}")
    print(f"   last 30% : {last[0]}")
    print(f"   result   : {'PASS' if ok else 'FAIL'}\n")
    return ok, f_p + l_p


def main():
    if not mt5.initialize():
        raise SystemExit("MT5 is not running. Open MT5 first.")
    try:
        print("RANGING rule on H1 (ADX <= 18, buy RSI < 30, sell RSI > 70, stop 1.5 ATR, target 1.5 ATR)")
        print(f"Same fixed rule on every pair, {LOT} lot, cost per trade {COST:.2f} USD\n")
        passes, tested, everything = 0, 0, []
        for sym in SYMBOLS:
            res = run(sym)
            if res is None:
                continue
            tested += 1
            passes += res[0]
            everything += res[1]
        print(f"Pairs passed: {passes} of {tested}")
        print(f"All pairs together: {stats(everything)[0]}")
        print("If most pairs pass, the idea may be real -> demo test. If only EURUSD passes, it was luck.")
        print("Paste this whole output to me.")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
