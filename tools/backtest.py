"""
BACKTEST - "how would SuperAI's trade-plan rules have done in the past?"

Replays the same rules as the live Trade plan on history (MT5 or Yahoo): every 4 hours it computes the trend
(D1 x2, H4 x1.5, H1) + RSI, and when the outlook is UP/DOWN it places Plan A (pullback limit order, stop behind the
level, TP1 = 1.5R where half is closed and the stop moves to entry, TP2 = 2.5R). Spread/costs are included.
Results in R (R = the money risked per trade; with 1% risk, +10R = +10%).
News sentiment cannot be replayed (no old headlines), so live results can differ.
"""
import numpy as np
import pandas as pd

from core.runtime import runtime
from tools.registry import tool
from tools import market as M

COST = {"EURUSD": 0.00012, "GBPUSD": 0.00015, "USDJPY": 0.015, "GOLD": 0.35, "SILVER": 0.035}


def _score_rsi(h1, h4, d1):
    sc = lambda df: M.trend(df)[1] if len(df) > 60 else 0
    s_d1, s_h4, s_h1 = sc(d1), sc(h4), sc(h1)
    rsi = float(M.indicators(h1.tail(200))["rsi"].iloc[-1])
    trend_pts = (s_d1 * 2 + s_h4 * 1.5 + s_h1) / 5
    rsi_pts = -2 if rsi > 75 else -1 if rsi > 68 else 2 if rsi < 25 else 1 if rsi < 32 else 0
    return trend_pts + rsi_pts, rsi


def run(symbol, days=365, step_hours=4, only_best_hours=False):
    key = M._key(symbol)
    h1_all, src = M.get_bars(key, "H1", min(int(days) * 24 + 600, 20000))
    d1_all, _ = M.get_bars(key, "D1", int(days) + 300)
    if len(h1_all) < 800:
        raise RuntimeError("not enough H1 history")
    cost = COST.get(key, float(h1_all["close"].iloc[-1]) * 0.0002)
    h1_ind = M.indicators(h1_all)
    loc_hours = h1_all.index.tz_convert(M.TZ).hour
    best = None
    if only_best_hours:
        rng = (h1_all["high"] - h1_all["low"]) / h1_all["close"]
        prof = rng.groupby(loc_hours).mean()
        best = set(prof[prof >= prof.quantile(0.5)].index)
    trades, i = [], 600
    idx = h1_all.index
    n = len(h1_all)
    while i < n - 2:
        t = idx[i]
        if t.hour % step_hours or (best is not None and loc_hours[i] not in best):
            i += 1
            continue
        h1 = h1_all.iloc[max(0, i - 500):i + 1]
        h4 = h1.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                    "volume": "sum"}).dropna()
        d1 = d1_all[d1_all.index < t.normalize()].tail(300)
        score, rsi = _score_rsi(h1, h4, d1)
        direction = "UP" if score >= 2.5 else "DOWN" if score <= -2.5 else None
        if not direction or (direction == "UP" and rsi > 72) or (direction == "DOWN" and rsi < 28):
            i += 1
            continue
        price = float(h1["close"].iloc[-1])
        atr = float(h1_ind["atr"].iloc[i])
        ema20 = float(h1_ind["ema20"].iloc[i])
        res, sup = M.swing_levels(h1.tail(300), price, 300)
        if direction == "UP":
            cands = [x for x in (ema20, sup[0] if sup else None) if x and price - 1.5 * atr <= x < price]
            entry = max(cands) if cands else price - 0.5 * atr
            sl_ref = (sup[0] if sup and sup[0] < entry else entry) - 0.5 * atr
            sl = max(min(sl_ref, entry - 0.8 * atr), entry - 2 * atr)
            risk = entry - sl
            tp1, tp2 = entry + 1.5 * risk, entry + 2.5 * risk
        else:
            cands = [x for x in (ema20, res[0] if res else None) if x and price < x <= price + 1.5 * atr]
            entry = min(cands) if cands else price + 0.5 * atr
            sl_ref = (res[0] if res and res[0] > entry else entry) + 0.5 * atr
            sl = min(max(sl_ref, entry + 0.8 * atr), entry + 2 * atr)
            risk = sl - entry
            tp1, tp2 = entry - 1.5 * risk, entry - 2.5 * risk
        # wait max 12 bars for the limit order
        filled_at = None
        for j in range(i + 1, min(n, i + 13)):
            b = h1_all.iloc[j]
            if (direction == "UP" and b.low <= entry) or (direction == "DOWN" and b.high >= entry):
                filled_at = j
                break
        if filled_at is None:
            i += 1
            continue
        r_total, half_done, stop = 0.0, False, sl
        exit_j, outcome = None, ""
        for j in range(filled_at, min(n, filled_at + 72)):
            b = h1_all.iloc[j]
            hit_stop = b.low <= stop if direction == "UP" else b.high >= stop
            hit_t1 = b.high >= tp1 if direction == "UP" else b.low <= tp1
            hit_t2 = b.high >= tp2 if direction == "UP" else b.low <= tp2
            if hit_stop:                              # worst case first when both inside one bar
                if not half_done:
                    r_total -= 1.0                    # full loss = -1R (after TP1 the rest closes at entry = 0)
                outcome = "stop at entry after TP1" if half_done else "stop-loss"
                exit_j = j
                break
            if not half_done and hit_t1:
                r_total += 0.75                       # half closed at 1.5R
                half_done, stop = True, entry
            if half_done and hit_t2:
                r_total += 1.25                       # other half at 2.5R
                outcome = "TP2"
                exit_j = j
                break
        if exit_j is None:                            # time exit after 3 days
            exit_j = min(n - 1, filled_at + 71)
            last = float(h1_all["close"].iloc[exit_j])
            move = (last - entry) if direction == "UP" else (entry - last)
            r_total += (move / risk) * (0.5 if half_done else 1)
            outcome = "time exit (3 days)"
        r_total -= cost / risk                         # spread / commission
        trades.append({"time": idx[filled_at], "dir": direction, "entry": entry, "sl": sl, "tp1": tp1, "tp2": tp2,
                       "R": round(r_total, 2), "outcome": outcome})
        i = exit_j + 1                                 # one trade at a time
    return summary(key, trades, src, days)


def summary(key, trades, src, days):
    if not trades:
        return {"key": key, "n": 0, "trades": [], "src": src, "days": days}
    r = np.array([t["R"] for t in trades])
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max())
    streak = cur = 0
    for x in r:
        cur = cur + 1 if x < 0 else 0
        streak = max(streak, cur)
    wins, losses = r[r > 0], r[r < 0]
    return {"key": key, "n": len(r), "win_rate": len(wins) / len(r) * 100, "total_R": float(r.sum()),
            "avg_R": float(r.mean()), "max_dd_R": dd, "losing_streak": streak,
            "profit_factor": float(wins.sum() / -losses.sum()) if len(losses) else None,
            "by_dir": {d: (int(sum(1 for t in trades if t["dir"] == d)),
                           float(sum(t["R"] for t in trades if t["dir"] == d))) for d in ("UP", "DOWN")},
            "equity": eq.tolist(), "trades": trades, "src": src, "days": days}


def text(s):
    if not s["n"]:
        return f"{s['key']}: no trades in {s['days']} days with these rules."
    pf = f"{s['profit_factor']:.2f}" if s["profit_factor"] else "-"
    verdict = ("GOOD - the rules had an edge" if s["avg_R"] > 0.15 and s["profit_factor"] and s["profit_factor"] > 1.2
               else "WEAK - small or no edge, be careful" if s["avg_R"] > -0.05 else "BAD - the rules lost money here")
    return (f"{s['key']} backtest ({s['days']} days, {s['src']}): {s['n']} trades, win rate {s['win_rate']:.0f}%, "
            f"total {s['total_R']:+.1f}R (= {s['total_R']:+.1f}% with 1% risk), avg {s['avg_R']:+.2f}R per trade, "
            f"profit factor {pf}, worst drawdown {s['max_dd_R']:.1f}R, longest losing streak {s['losing_streak']}.\n"
            f"  Buys {s['by_dir']['UP'][0]} ({s['by_dir']['UP'][1]:+.1f}R), sells {s['by_dir']['DOWN'][0]} "
            f"({s['by_dir']['DOWN'][1]:+.1f}R). Verdict: {verdict}")


@tool("BACKTEST SuperAI's trade-plan rules on past prices: win rate, total R (% with 1% risk), drawdown, losing "
      "streak per symbol - shows how much the rules can be trusted.",
      {"symbols": ("string", "comma list, default EURUSD,GOLD,SILVER"), "days": ("integer", "history days, default 365"),
       "only_best_hours": ("boolean", "only enter during the symbol's active hours")})
def backtest_rules(symbols="EURUSD,GOLD,SILVER", days=365, only_best_hours=False):
    out = []
    for s in [x.strip() for x in (symbols or "EURUSD,GOLD,SILVER").split(",") if x.strip()]:
        runtime.check_stop()
        runtime.emit("status", f"Backtesting {s}...")
        try:
            out.append(text(run(s, int(days or 365), 4, bool(only_best_hours))))
        except Exception as e:
            out.append(f"{s}: error {e}")
    return ("Backtest of the trade-plan rules (no news filter, costs included). Past results do not guarantee "
            "the future.\n" + "\n".join(out))


# ============================================================ honest walk-forward test
def _oneline(s):
    pf = f"{s['profit_factor']:.2f}" if s.get("profit_factor") else "-"
    return (f"{s['n']} trades, win {s['win_rate']:.0f}%, total {s['total_R']:+.1f}R, avg {s['avg_R']:+.2f}R, "
            f"PF {pf}, maxDD {s['max_dd_R']:.1f}R")


def walk_forward(symbol, days=720, step_hours=4, only_best_hours=False):
    """Run the fixed rules over history, then split the trades into an OLDER half and a
    RECENT (out-of-sample-like) half. The recent half is the honest estimate of live results."""
    full = run(symbol, days, step_hours, only_best_hours)
    trades = full["trades"]
    key, src = full["key"], full["src"]
    older = recent = None
    if len(trades) >= 10:
        mid = trades[len(trades) // 2]["time"]
        older = summary(key, [t for t in trades if t["time"] < mid], src, days)
        recent = summary(key, [t for t in trades if t["time"] >= mid], src, days)
    return {"full": full, "older": older, "recent": recent, "key": key, "src": src, "days": days, "n": full["n"]}


def wf_text(wf):
    key, full = wf["key"], wf["full"]
    if not full["n"]:
        return f"{key}: no trades with these rules - cannot judge."
    lines = [f"HONEST WALK-FORWARD TEST - {key} ({wf['days']} days, {wf['src']})",
             "Rules are FIXED (not fitted). Costs included. The RECENT half is the honest guide to live results.",
             "",
             "Full period:  " + _oneline(full)]
    o, n = wf["older"], wf["recent"]
    if o and n and o["n"] and n["n"]:
        lines.append("Older half:   " + _oneline(o))
        lines.append("Recent half:  " + _oneline(n))
        pf_ok = n.get("profit_factor") and n["profit_factor"] > 1.1
        if n["avg_R"] <= 0:
            v = ("The edge did NOT hold in the recent half -> treat this as NO reliable edge. "
                 "Do NOT risk real money on it.")
        elif o["avg_R"] > 0 and n["avg_R"] > 0 and pf_ok:
            v = ("A small edge held in BOTH halves - that is about as good as retail backtests get. "
                 "But it is SMALL, and live is worse (slippage, spread spikes, news). Demo for weeks first.")
        else:
            v = "Unstable across periods -> not trustworthy yet. Keep it on demo and keep collecting data."
        lines += ["", "VERDICT: " + v]
    else:
        lines += ["", "Not enough trades in each half to judge stability - use more days of history."]
    lines += ["", "Remember: a backtest is the BEST case, never a promise. Risk 0.5-1%, demo first, "
              "never trade with borrowed or needed money."]
    return "\n".join(lines)


@tool("HONEST walk-forward backtest: runs the fixed rules on history and splits into an older half and a recent "
      "(out-of-sample) half, so you can see if the edge is stable or just curve-fitting. Costs included.",
      {"symbol": ("string", "EURUSD / GOLD / ..."), "days": ("integer", "history days, default 720")})
def backtest_walkforward(symbol="EURUSD", days=720):
    runtime.emit("status", f"Honest walk-forward test on {symbol}...")
    try:
        return wf_text(walk_forward(symbol, int(days or 720), 4, False))
    except Exception as e:
        return f"{symbol}: error {e}"
