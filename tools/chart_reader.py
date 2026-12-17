"""
CHART READER - the AI reads the price chart (candles + volume) and works out WHERE THE VALUE IS, then adds the
trend and the news to give a graded plan (zone to watch, invalidation, target).

What "value" means here (all computed from the real candles, not guessed):
  * Value area (VAL - VAH) and point of control (POC): the price band where most trading happened. Price inside
    it = "fair value"; below = cheap end; above = expensive end.
  * Range position: where price sits in the last 20 days (discount / middle / premium).
  * Support and resistance: swing highs/lows (1h + 4h), yesterday's pivots.
  * A buy zone just above support (or a sell zone just under resistance), a stop idea beyond it, a target at the
    next level, and the reward-to-risk of that.

HONEST: this is a technical read plus news. It is NOT a prediction and NOT advice. Levels fail, news flips price,
most retail traders lose. Use a demo account or micro lots and never risk money you cannot lose.
"""
import numpy as np

from tools.registry import tool

DISCLAIMER = ("⚠ Technical read + news = a plan to WATCH, NOT a prediction and NOT advice. Levels fail and news can "
              "flip price instantly. Most retail traders lose. Demo / micro lots only; never risk money you can't lose.")


# ------------------------------------------------------------------ pure maths (testable)
def volume_profile(df, bins=40, va=0.70):
    """Value area + point of control from candles. Uses tick volume; falls back to time-at-price when volume is 0."""
    d = df.tail(300)
    if len(d) < 30:
        return None
    tp = ((d["high"] + d["low"] + d["close"]) / 3.0).values.astype(float)
    w = d["volume"].values.astype(float)
    if not np.isfinite(w).all() or w.sum() <= 0:
        w = np.ones_like(tp)
    lo, hi = float(tp.min()), float(tp.max())
    if hi <= lo:
        return None
    hist, edges = np.histogram(tp, bins=bins, range=(lo, hi), weights=w)
    i = int(hist.argmax())
    total, acc = float(hist.sum()), float(hist[i])
    l = r = i
    while acc < va * total and (l > 0 or r < len(hist) - 1):
        left = hist[l - 1] if l > 0 else -1.0
        right = hist[r + 1] if r < len(hist) - 1 else -1.0
        if right >= left:
            r += 1; acc += hist[r]
        else:
            l -= 1; acc += hist[l]
    return {"poc": float((edges[i] + edges[i + 1]) / 2), "val": float(edges[l]), "vah": float(edges[r + 1])}


def range_position(daily, price, n=20):
    d = daily.tail(n)
    hi, lo = float(d["high"].max()), float(d["low"].min())
    if hi <= lo:
        return 0.5, lo, hi
    return (price - lo) / (hi - lo), lo, hi


def zone_word(pos):
    return "DISCOUNT (cheap end of the 20-day range)" if pos < 0.33 else \
           "PREMIUM (expensive end of the 20-day range)" if pos > 0.67 else "MIDDLE of the 20-day range"


def value_word(price, vp):
    if not vp:
        return "n/a"
    if price < vp["val"]:
        return "BELOW value (cheap vs where most trading happened)"
    if price > vp["vah"]:
        return "ABOVE value (expensive vs where most trading happened)"
    return "INSIDE value (fair price)"


def nearest(cands, price, above):
    """cands: [(price, label)]. Nearest level above (or below) price."""
    pool = [(p, l) for p, l in cands if (p > price if above else p < price)]
    if not pool:
        return None
    return min(pool, key=lambda x: abs(x[0] - price))


def grade_plan(direction, price, atr, sup, res, vp, pos, tech_dir, news_dir):
    """direction: 'UP' | 'DOWN'. Returns the plan dict with a 0-4 confluence score."""
    if direction == "UP":
        if not sup:
            return None
        zone = (sup[0], sup[0] + 0.5 * atr)
        in_zone = price <= zone[1]
        entry = price if in_zone else (zone[0] + zone[1]) / 2
        stop = sup[0] - 0.5 * atr
        target = res[0] if res else price + 2 * atr
        good_loc = pos < 0.5 or in_zone or (vp is not None and price <= vp["poc"])
    else:
        if not res:
            return None
        zone = (res[0] - 0.5 * atr, res[0])
        in_zone = price >= zone[0]
        entry = price if in_zone else (zone[0] + zone[1]) / 2
        stop = res[0] + 0.5 * atr
        target = sup[0] if sup else price - 2 * atr
        good_loc = pos > 0.5 or in_zone or (vp is not None and price >= vp["poc"])
    risk = abs(entry - stop)
    reward = abs(target - entry)
    rr = reward / risk if risk > 0 else 0.0
    pts = 0
    pts += 1 if tech_dir == direction else 0
    pts += 1 if news_dir == direction else 0
    pts += 1 if good_loc else 0
    pts += 1 if rr >= 1.5 else 0
    grade = {4: "A", 3: "B", 2: "C"}.get(pts, "WAIT")
    return {"dir": direction, "zone": zone, "in_zone": bool(in_zone), "entry": float(entry), "stop": float(stop),
            "target": float(target), "rr": float(rr), "points": pts, "grade": grade}


def _dir_of(combined):
    c = (combined or "").upper()
    if "CONFLICT" in c or "NO CLEAR" in c:
        return None
    if "DOWN" in c and "UP" not in c.replace("SETUP", ""):
        return "DOWN"
    if "UP" in c.replace("SETUP", "") and "DOWN" not in c:
        return "UP"
    return None


# ------------------------------------------------------------------ data layer
def read_chart(symbol):
    """Gather the chart facts for one symbol (1h + 4h + daily candles)."""
    from tools import market as M
    key = M._key(symbol)
    tick = M.get_tick(key)
    price = float(tick["last"])
    h1, src = M.get_bars(key, "H1", 500)
    try:
        h4, _ = M.get_bars(key, "H4", 400)
    except Exception:
        h4 = None
    d1, _ = M.get_bars(key, "D1", 300)
    atr = float(M.indicators(h1)["atr"].iloc[-1])
    vp = volume_profile(h1)
    pos, lo20, hi20 = range_position(d1, price)

    res_c, sup_c = [], []
    for df, tag in ((h1, "1h"), (h4, "4h")):
        if df is None:
            continue
        r, s = M.swing_levels(df, price, lookback=300)
        res_c += [(x, f"{tag} swing high") for x in r]
        sup_c += [(x, f"{tag} swing low") for x in s]
    try:
        pv = M.pivots(d1)
        res_c += [(pv["R1"], "daily R1"), (pv["R2"], "daily R2")]
        sup_c += [(pv["S1"], "daily S1"), (pv["S2"], "daily S2")]
        res_c.append((pv["P"], "daily pivot")); sup_c.append((pv["P"], "daily pivot"))
    except Exception:
        pass
    if vp:
        res_c.append((vp["vah"], "value-area high")); sup_c.append((vp["val"], "value-area low"))
        res_c.append((vp["poc"], "point of control")); sup_c.append((vp["poc"], "point of control"))
    sup = nearest(sup_c, price, above=False)
    res = nearest(res_c, price, above=True)
    return {"key": key, "name": (M.symbols().get(key, {}) or {}).get("name", key), "price": price, "atr": atr,
            "vp": vp, "pos": pos, "lo20": lo20, "hi20": hi20, "sup": sup, "res": res, "source": src,
            "fmt": (lambda x: M.fmt(x, price))}


def _ai_read(facts_text):
    """Ask the brain for a short plain-English read of the FACTS (numbers come only from the facts)."""
    try:
        from core.llm import main_brain, strip_think
        sysmsg = ("You are a careful trading-chart explainer. Using ONLY the facts given (never invent numbers), "
                  "write 4 short bullet lines in simple English: (1) where the value is and where price sits, "
                  "(2) what the trend and news add, (3) the level to watch and what would invalidate the idea, "
                  "(4) one honest risk. Never promise profit and never say 'will'. Say 'could' or 'watch'.")
        r = main_brain().chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": facts_text}])
        t = strip_think(r.get("content", "") or "").strip()
        return t or ""
    except Exception:
        return ""


def full_read(symbol, news=None, ai=True):
    """Chart value + trend + news -> {'text': ..., 'label': ...} for the widget / chat."""
    from tools import signals as S
    ch = read_chart(symbol)
    h = S.combined_hint(symbol, news=news)
    f = ch["fmt"]
    price, atr = ch["price"], ch["atr"]
    tech_dir = "UP" if h["lean"].startswith("LEAN UP") else "DOWN" if h["lean"].startswith("LEAN DOWN") else None
    news_dir = (h.get("news") or {}).get("dir")
    direction = _dir_of(h.get("combined"))

    lines = [f"{ch['name']} @ {f(price)}  [{ch['source']}]", "",
             "■ WHERE IS THE VALUE (from the candles)"]
    if ch["vp"]:
        v = ch["vp"]
        lines.append(f"  Fair-value band: {f(v['val'])} – {f(v['vah'])}   (most-traded price {f(v['poc'])})")
    lines.append(f"  Price is {value_word(price, ch['vp'])}")
    lines.append(f"  20-day range {f(ch['lo20'])} – {f(ch['hi20'])}: price is in the {zone_word(ch['pos'])}")
    lines.append(f"  Nearest support:    " + (f"{f(ch['sup'][0])}  ({ch['sup'][1]})" if ch['sup'] else "none nearby"))
    lines.append(f"  Nearest resistance: " + (f"{f(ch['res'][0])}  ({ch['res'][1]})" if ch['res'] else "none nearby"))
    lines += ["", "■ TREND + NEWS", f"  Hint: {h.get('combined','-')}",
              f"  Trend: {h['lean']}   News: {(h.get('news') or {}).get('dir','?')} / "
              f"{(h.get('news') or {}).get('impact','?')} — {(h.get('news') or {}).get('why','')}"]

    plan = grade_plan(direction, price, atr, ch["sup"], ch["res"], ch["vp"], ch["pos"], tech_dir, news_dir) \
        if direction else None
    lines += ["", "■ PLAN TO WATCH"]
    if plan:
        side = "BUY" if plan["dir"] == "UP" else "SELL"
        lines.append(f"  {side} idea — grade {plan['grade']}  ({plan['points']}/4 things agree: trend, news, location, reward/risk)")
        lines.append(f"  Zone to watch:  {f(min(plan['zone']))} – {f(max(plan['zone']))}   "
                     + ("(price is IN the zone now)" if plan["in_zone"] else "(price is NOT there yet — wait for it)"))
        lines.append(f"  Idea is wrong if price goes past: {f(plan['stop'])}")
        lines.append(f"  First target: {f(plan['target'])}   Reward : risk = {plan['rr']:.1f} : 1"
                     + ("   (poor — skip)" if plan["rr"] < 1.5 else ""))
        label = f"{'LEAN UP' if plan['dir']=='UP' else 'LEAN DOWN'} · grade {plan['grade']} ({plan['points']}/4)"
        if plan["grade"] == "WAIT":
            lines.append("  Not enough things agree — better to WAIT.")
    else:
        lines.append("  No clean idea: trend and news do not agree (or no level to trade from) → WAIT.")
        if ch["sup"] and ch["res"]:
            lines.append(f"  Watch: a hold above {f(ch['sup'][0])} is bullish; a break below it is bearish. "
                         f"Resistance sits at {f(ch['res'][0])}.")
        label = "WAIT — no clean edge"

    if ai:
        facts = "\n".join(lines)
        txt = _ai_read(facts)
        if txt:
            lines += ["", "■ AI READ", txt]
    lines += ["", DISCLAIMER]
    return {"text": "\n".join(lines), "label": label, "plan": plan}


@tool("CHART READER: the AI reads the candles + volume to find where the VALUE is (fair-value band, support / "
      "resistance, discount vs premium), then adds trend and news into a graded plan: zone to watch, where the idea "
      "is wrong, first target, reward:risk. NOT a prediction and NOT advice.",
      {"symbol": ("string", "e.g. EURUSD, GOLD, SILVER")})
def chart_read(symbol="GOLD"):
    return full_read(symbol)["text"]
