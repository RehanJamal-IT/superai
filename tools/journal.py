"""
TRADING JOURNAL - reads your closed trades from MetaTrader 5 (READ-ONLY: history only, never trades) and finds
where you make and lose money: by symbol, hour (Dubai), weekday, buy/sell, holding time - and your MISTAKES:
no stop-loss, trading right before big news, revenge trades after a loss, over-trading days, holding losers
longer than winners, risking too much.
"""
import datetime as dt
import time
from collections import defaultdict

import numpy as np

from core.config import config
from core.runtime import runtime
from tools.registry import tool
from tools import market as M

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _mt5():
    mt5 = M._mt5()
    if not mt5:
        raise RuntimeError("MetaTrader 5 is not running. Open your Pepperstone MT5 and log in - the journal reads "
                           "your trade history from it (read-only).")
    return mt5


def trades(days=30):
    """Closed trades (one row per position) from MT5 history."""
    mt5 = _mt5()
    # broker server time offset (bars/deals are in server time)
    try:
        name = M._mt5_name("EURUSD") or M._mt5_name("GOLD")
        if name:
            M._server_offset_hours(mt5, name)
    except Exception:
        pass
    off = M._mt5_state.get("offset", 0) * 3600
    to = dt.datetime.now() + dt.timedelta(days=1)
    frm = dt.datetime.now() - dt.timedelta(days=int(days))
    deals = mt5.history_deals_get(frm, to) or []
    pos = defaultdict(list)
    for d in deals:
        if d.type in (0, 1) and d.position_id:            # buy / sell deals only (no balance, credit ...)
            pos[d.position_id].append(d)
    out = []
    for pid, ds in pos.items():
        ins = [d for d in ds if d.entry == 0]
        outs = [d for d in ds if d.entry in (1, 2, 3)]
        if not ins or not outs:
            continue                                        # still open
        vol_in = sum(d.volume for d in ins)
        open_p = sum(d.price * d.volume for d in ins) / vol_in
        vol_out = sum(d.volume for d in outs) or vol_in
        close_p = sum(d.price * d.volume for d in outs) / vol_out
        profit = sum(d.profit + d.commission + d.swap + getattr(d, "fee", 0) for d in ds)
        sl = 0.0
        try:
            orders = mt5.history_orders_get(position=pid) or []
            sls = [o.sl for o in orders if o.sl]
            sl = sls[0] if sls else 0.0
        except Exception:
            pass
        t_open = min(d.time for d in ins) - off
        t_close = max(d.time for d in outs) - off
        out.append({"id": pid, "symbol": ins[0].symbol, "side": "BUY" if ins[0].type == 0 else "SELL",
                    "volume": vol_in, "open": open_p, "close": close_p, "t_open": t_open, "t_close": t_close,
                    "minutes": (t_close - t_open) / 60, "profit": profit, "sl": sl,
                    "comment": ins[0].comment})
    out.sort(key=lambda t: t["t_close"])
    return out


def _group(tr, keyfn):
    g = defaultdict(list)
    for t in tr:
        g[keyfn(t)].append(t["profit"])
    return {k: {"n": len(v), "net": sum(v), "win": sum(p > 0 for p in v) / len(v) * 100} for k, v in g.items()}


def analyse(days=30):
    tr = trades(days)
    if not tr:
        return {"trades": [], "n": 0}
    p = np.array([t["profit"] for t in tr])
    wins, losses = p[p > 0], p[p <= 0]
    equity = np.cumsum(p)
    peak = np.maximum.accumulate(np.r_[0, equity])[1:]
    dd = float((peak - equity).max()) if len(equity) else 0
    loc = lambda ts: dt.datetime.fromtimestamp(ts, M.TZ)
    res = {
        "trades": tr, "n": len(tr), "net": float(p.sum()), "win_rate": len(wins) / len(p) * 100,
        "avg_win": float(wins.mean()) if len(wins) else 0, "avg_loss": float(losses.mean()) if len(losses) else 0,
        "profit_factor": float(wins.sum() / -losses.sum()) if len(losses) and losses.sum() < 0 else None,
        "expectancy": float(p.mean()), "max_dd": dd, "biggest_loss": float(p.min()), "biggest_win": float(p.max()),
        "by_symbol": _group(tr, lambda t: t["symbol"]),
        "by_hour": _group(tr, lambda t: loc(t["t_open"]).hour),
        "by_weekday": _group(tr, lambda t: DAYS[loc(t["t_open"]).weekday()]),
        "by_side": _group(tr, lambda t: t["side"]),
        "by_hold": _group(tr, lambda t: "< 15 min" if t["minutes"] < 15 else "15-60 min" if t["minutes"] < 60
                          else "1-4 h" if t["minutes"] < 240 else "4-24 h" if t["minutes"] < 1440 else "> 1 day"),
        "equity": equity.tolist(),
    }
    win_t = [t["minutes"] for t in tr if t["profit"] > 0]
    loss_t = [t["minutes"] for t in tr if t["profit"] <= 0]
    res["hold_win"] = float(np.mean(win_t)) if win_t else 0
    res["hold_loss"] = float(np.mean(loss_t)) if loss_t else 0
    res["mistakes"] = mistakes(tr, res)
    return res


def mistakes(tr, res):
    out = []
    # 1) no stop-loss
    nosl = [t for t in tr if not t["sl"]]
    if nosl:
        out.append(("No stop-loss", len(nosl), sum(t["profit"] for t in nosl),
                    "Always set the stop-loss when you open the trade."))
    # 2) opened near high-impact news (calendar collected by SuperAI)
    try:
        ev = M._events(24 * 60, 0, ("High",))
        near = [t for t in tr if any(abs(t["t_open"] - e[2]) < 1800 for e in ev)]
        if near:
            out.append(("Opened within 30 min of high-impact news", len(near), sum(t["profit"] for t in near),
                        "Wait until ~30 min after big news - spikes hit stops on both sides."))
    except Exception:
        pass
    # 3) revenge trades: opened within 15 min after a losing trade closed
    rev = []
    for a, b in zip(tr, tr[1:]):
        if a["profit"] < 0 and 0 <= b["t_open"] - a["t_close"] < 900:
            rev.append(b)
    if rev:
        out.append(("Revenge trade (new trade <15 min after a loss)", len(rev), sum(t["profit"] for t in rev),
                    "After a loss take a 30-minute break before the next trade."))
    # 4) over-trading days
    per_day = defaultdict(list)
    for t in tr:
        per_day[dt.datetime.fromtimestamp(t["t_open"], M.TZ).date()].append(t)
    limit = int(config.get("journal_max_trades_day", 6))
    over = [t for d, ts in per_day.items() if len(ts) > limit for t in ts]
    if over:
        out.append((f"Over-trading (more than {limit} trades a day)", len(over), sum(t["profit"] for t in over),
                    f"Set a daily limit of {limit} trades and a daily max loss."))
    # 5) holding losers longer than winners
    if res["hold_loss"] > res["hold_win"] * 1.5 and res["hold_win"]:
        out.append(("Holding losing trades longer than winners", None, None,
                    f"Losers held {res['hold_loss']:.0f} min vs winners {res['hold_win']:.0f} min - cut losses at "
                    f"the stop, let winners reach the target."))
    # 6) too much risk on one trade
    try:
        bal = M._mt5().account_info().balance
        start_bal = bal - res["net"]
        big = [t for t in tr if t["profit"] < 0 and -t["profit"] > start_bal * 0.02]
        if big:
            out.append(("Lost more than 2% of the account in one trade", len(big), sum(t["profit"] for t in big),
                        "Use the lot size from the Trade plan (risk 1%)."))
    except Exception:
        pass
    # 7) small wins, big losses
    if res["avg_loss"] and res["avg_win"] and abs(res["avg_loss"]) > res["avg_win"] * 1.3:
        out.append(("Average loss bigger than average win", None, None,
                    f"Avg win {res['avg_win']:.2f} vs avg loss {res['avg_loss']:.2f} - aim for reward:risk 1.5 or more."))
    return out


def report_text(r, days):
    if not r["n"]:
        return f"No closed trades in the last {days} days."
    pf = f"{r['profit_factor']:.2f}" if r["profit_factor"] else "-"
    lines = [f"TRADING JOURNAL - last {days} days: {r['n']} trades, net {r['net']:+.2f}",
             f"Win rate {r['win_rate']:.0f}% | avg win {r['avg_win']:.2f} | avg loss {r['avg_loss']:.2f} | "
             f"profit factor {pf} | per trade {r['expectancy']:+.2f} | max drawdown {r['max_dd']:.2f}",
             f"Hold time: winners {r['hold_win']:.0f} min, losers {r['hold_loss']:.0f} min"]

    def best_worst(title, g):
        if not g:
            return
        items = sorted(g.items(), key=lambda kv: kv[1]["net"])
        lines.append(f"{title}: best " + ", ".join(f"{k} {v['net']:+.0f} ({v['n']})" for k, v in items[::-1][:3])
                     + " | worst " + ", ".join(f"{k} {v['net']:+.0f} ({v['n']})" for k, v in items[:3]))
    best_worst("Symbols", r["by_symbol"])
    best_worst("Hours (Dubai)", {f"{k:02d}h": v for k, v in r["by_hour"].items()})
    best_worst("Weekdays", r["by_weekday"])
    best_worst("Buy/Sell", r["by_side"])
    best_worst("Holding time", r["by_hold"])
    if r["mistakes"]:
        lines.append("MISTAKES that cost money:")
        for name, n, money, fix in r["mistakes"]:
            lines.append(f"- {name}" + (f": {n} trades, result {money:+.2f}" if n else "") + f" -> {fix}")
    else:
        lines.append("No typical mistakes found - good discipline.")
    return "\n".join(lines)


def weekly_report():
    r = analyse(7)
    txt = report_text(r, 7)
    runtime.emit("alert", "📒 Weekly trading journal:\n" + txt)
    try:
        from tools import notify
        notify.send("📒 Weekly trading journal\n" + txt)
    except Exception:
        pass
    return txt


@tool("TRADING JOURNAL from his MT5 history (read-only): win rate, profit factor, best/worst symbols, hours, "
      "weekdays, and the MISTAKES that cost him money (no stop-loss, trading before news, revenge trades, "
      "over-trading, holding losers, too much risk) with how to fix them.",
      {"days": ("integer", "look back days, default 30")})
def trade_journal(days=30):
    runtime.emit("status", "Reading MT5 trade history...")
    return report_text(analyse(int(days or 30)), int(days or 30))
