"""
Multi-timeframe TREND LEAN + news for one symbol (5m / 15m / 30m / 1h / 1d).

HONEST: this is a technical LEAN built from moving averages, MACD and RSI — it is NOT a prediction and
NOT financial advice. Markets can move against any lean at any time, especially on news. Most retail
traders lose money. Use it only as one input, trade a demo or micro lots, and never risk money you
can't afford to lose.
"""
from tools.registry import tool

# (market tf code, pretty label, weight toward the overall lean) - higher timeframe = more weight
TFS = [("M5", "5m", 0.5), ("M15", "15m", 0.75), ("M30", "30m", 1.0), ("H1", "1h", 1.5), ("D1", "1d", 2.0)]


def _dir(score):
    return "UP" if score >= 2 else "DOWN" if score <= -2 else "FLAT"


def tf_scores(symbol):
    """Fast: only the trend score for 5m/15m/30m/1h/1d. Returns {'rows': [{tf, score, dir}], 'up': n, 'down': n}.
    score is -5..+5 (positive = up). Used by the mini ticker."""
    from tools import market as M
    key = M._key(symbol)
    rows, up, dn = [], 0, 0
    for tf, label, _w in TFS:
        try:
            df, _src = M.get_bars(key, tf, 300 if tf == "D1" else 400)
            _lab, score, _r = M.trend(df)
            d = _dir(score)
            up += d == "UP"
            dn += d == "DOWN"
            rows.append({"tf": label, "score": int(score), "dir": d})
        except Exception:
            rows.append({"tf": label, "score": None, "dir": "NA"})
    return {"rows": rows, "up": up, "down": dn}


def timeframe_hint(symbol):
    """Return a dict: price, name, per-timeframe trend, an honest overall lean, and headlines."""
    from tools import market as M
    key = M._key(symbol)
    out = {"symbol": key, "name": key, "price": None, "rows": [], "lean": "NO CLEAR EDGE",
           "reason": "", "news": [], "source": ""}
    try:
        tick = M.get_tick(key)
        out["price"] = tick.get("last")
        out["source"] = tick.get("source", "")
        out["name"] = (M.symbols().get(key, {}) or {}).get("name", key)
    except Exception as e:
        out["reason"] = f"no price: {e}"
    total = 0.0
    ups = downs = 0
    for tf, label, w in TFS:
        try:
            df, src = M.get_bars(key, tf, 300 if tf == "D1" else 400)
            lab, score, r = M.trend(df)
            d = _dir(score)
            total += score * w
            if d == "UP":
                ups += 1
            elif d == "DOWN":
                downs += 1
            out["rows"].append({"tf": label, "trend": lab, "score": int(score),
                                "rsi": round(float(r.rsi), 0), "dir": d})
            out["source"] = src
        except Exception as e:
            out["rows"].append({"tf": label, "error": str(e)[:60]})
    out["score"] = round(total, 1)

    # honest lean: needs a real edge AND the higher timeframes not fighting it
    if total >= 3 and downs == 0:
        out["lean"] = "LEAN UP"
    elif total <= -3 and ups == 0:
        out["lean"] = "LEAN DOWN"
    elif total >= 3:
        out["lean"] = "LEAN UP — but timeframes disagree (risky)"
    elif total <= -3:
        out["lean"] = "LEAN DOWN — but timeframes disagree (risky)"
    else:
        out["lean"] = "NO CLEAR EDGE — better to wait"
    out["agree"] = f"{ups} up / {downs} down of {len([t for t in TFS])} timeframes"

    try:
        from tools import market as M
        txt = M.market_news(key, 24)
        heads = [ln.strip() for ln in txt.splitlines() if ln.strip().startswith("-")][:3]
        out["news"] = heads
    except Exception:
        pass
    return out


def hint_text(h):
    lines = [f"{h['name']} @ {h['price']}  [{h.get('source','')}]",
             f"HINT: {h['lean']}   ({h.get('agree','')}, score {h.get('score',0):+})",
             "Timeframes:"]
    for r in h["rows"]:
        if "error" in r:
            lines.append(f"  {r['tf']}: n/a")
        else:
            lines.append(f"  {r['tf']}: {r['trend']}  (RSI {r['rsi']:.0f})")
    if h.get("news"):
        lines.append("News:")
        lines += [f"  {n}" for n in h["news"]]
    lines.append("")
    lines.append("⚠ This is a technical lean, NOT a prediction and NOT advice. News can flip it instantly. "
                 "Most retail traders lose. Use demo / micro lots; never risk money you can't lose.")
    return "\n".join(lines)


# ---------------------------------------------------------------- news understanding (AI) + combined
_BULL = ("rate cut", "cuts rates", "dovish", "weak dollar", "dollar falls", "dollar weak", "lower yields",
         "yields fall", "safe haven", "safe-haven", "war", "escalat", "tension", "stimulus", "inflation rises",
         "beats", "strong demand", "shortage", "buying")
_BEAR = ("rate hike", "hikes rates", "hawkish", "strong dollar", "dollar rises", "dollar strong", "higher yields",
         "yields rise", "risk-on", "risk on", "ceasefire", "peace deal", "rate hold", "misses", "weak demand",
         "oversupply", "selling", "profit taking", "profit-taking")


def _keyword_impact(headlines):
    text = " ".join(headlines).lower()
    up = sum(text.count(w) for w in _BULL)
    dn = sum(text.count(w) for w in _BEAR)
    if up == 0 and dn == 0:
        return {"dir": "NEUTRAL", "impact": "low", "why": "no clear news driver", "by": "keywords"}
    d = "UP" if up > dn else "DOWN" if dn > up else "NEUTRAL"
    strong = abs(up - dn)
    imp = "high" if strong >= 3 else "medium" if strong == 2 else "low"
    return {"dir": d, "impact": imp, "why": f"{up} bullish vs {dn} bearish words", "by": "keywords"}


def count_news(headlines):
    """How many headlines are GOOD for price (bullish words) and how many BAD (bearish words). Each headline
    counts once. Returns (good, bad)."""
    good = bad = 0
    for h in headlines or []:
        t = h.lower()
        u = sum(t.count(w) for w in _BULL)
        d = sum(t.count(w) for w in _BEAR)
        if u > d:
            good += 1
        elif d > u:
            bad += 1
    return good, bad


def news_impact_ai(symbol, hours=6):
    """Let the AI READ the latest headlines and judge the likely short-term price impact. Falls back to a
    keyword scan if the AI brain is not available. Returns {dir, impact, why, by, headlines}."""
    from tools import market as M
    key = M._key(symbol)
    name = (M.symbols().get(key, {}) or {}).get("name", key)
    try:
        txt = M.market_news(key, hours)
        heads = [ln.strip().lstrip("- ").strip() for ln in txt.splitlines() if ln.strip().startswith("-")][:12]
    except Exception:
        heads = []
    if not heads:
        return {"dir": "NEUTRAL", "impact": "low", "why": "no fresh headlines", "by": "none", "headlines": [],
                "good": 0, "bad": 0}
    try:
        from core.llm import main_brain, strip_think
        sysmsg = (
            "You are a forex / commodities news analyst. Read the headlines for " + name + " and decide the NET "
            "likely SHORT-TERM impact on its price. Rules of thumb: a WEAKER US dollar, LOWER bond yields, "
            "rate-CUT expectations, safe-haven demand and geopolitical tension usually push GOLD, SILVER and "
            "EURUSD UP; a STRONGER dollar, HIGHER yields and rate HIKES push them DOWN. "
            "Reply with ONLY compact JSON, no other text: "
            '{"dir":"UP|DOWN|NEUTRAL","impact":"high|medium|low","why":"<=12 words"}. '
            "If the headlines are mixed or irrelevant, use NEUTRAL / low."
        )
        user = "Headlines (newest first):\n" + "\n".join(f"- {h}" for h in heads)
        r = main_brain().chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": user}])
        import json as _json
        import re as _re
        raw = strip_think(r.get("content", "") or "")
        m = _re.search(r"\{.*\}", raw, _re.S)
        if m:
            d = _json.loads(m.group(0))
            out = {"dir": str(d.get("dir", "NEUTRAL")).upper(), "impact": str(d.get("impact", "low")).lower(),
                   "why": str(d.get("why", ""))[:80], "by": "AI", "headlines": heads}
            out["good"], out["bad"] = count_news(heads)
            if out["dir"] not in ("UP", "DOWN", "NEUTRAL"):
                out["dir"] = "NEUTRAL"
            return out
    except Exception:
        pass
    fb = _keyword_impact(heads); fb["headlines"] = heads
    fb["good"], fb["bad"] = count_news(heads)
    return fb


def combined_hint(symbol, news=None):
    """Blend the 5-timeframe technical lean with the AI news impact into ONE honest hint."""
    h = timeframe_hint(symbol)
    ni = news or news_impact_ai(symbol)
    tech_up = h["lean"].startswith("LEAN UP")
    tech_dn = h["lean"].startswith("LEAN DOWN")
    n_up = ni["dir"] == "UP"
    n_dn = ni["dir"] == "DOWN"
    strong_news = ni["impact"] in ("high", "medium")

    if tech_up and n_up:
        combo = "STRONG LEAN UP (trend + news agree)"
    elif tech_dn and n_dn:
        combo = "STRONG LEAN DOWN (trend + news agree)"
    elif (tech_up and n_dn) or (tech_dn and n_up):
        combo = "CONFLICT — trend and news disagree → better to WAIT"
    elif tech_up:
        combo = "LEAN UP (trend)" + ("  · news says wait" if ni["dir"] == "NEUTRAL" else "")
    elif tech_dn:
        combo = "LEAN DOWN (trend)" + ("  · news says wait" if ni["dir"] == "NEUTRAL" else "")
    elif n_up and strong_news:
        combo = "NEWS LEAN UP (no trend yet — risky)"
    elif n_dn and strong_news:
        combo = "NEWS LEAN DOWN (no trend yet — risky)"
    else:
        combo = "NO CLEAR EDGE — better to wait"
    h["news"] = ni
    h["combined"] = combo
    return h


def combined_text(h):
    ni = h.get("news") or {}
    lines = [f"{h['name']} @ {h['price']}  [{h.get('source','')}]",
             f"➤ COMBINED HINT: {h.get('combined','-')}",
             f"   Trend lean: {h['lean']}  (score {h.get('score',0):+})",
             f"   News ({ni.get('by','?')}): {ni.get('dir','?')} / {ni.get('impact','?')} — {ni.get('why','')}",
             "Timeframes:"]
    for r in h["rows"]:
        lines.append(f"  {r['tf']}: n/a" if "error" in r else f"  {r['tf']}: {r['trend']}  (RSI {r['rsi']:.0f})")
    if ni.get("headlines"):
        lines.append("News read:")
        lines += [f"  - {x}" for x in ni["headlines"][:4]]
    lines.append("")
    lines.append("⚠ Trend + AI news = a LEAN, NOT a prediction and NOT advice. News can flip price instantly and "
                 "the AI can be wrong. Most retail traders lose. Use demo / micro lots; never risk money you can't lose.")
    return "\n".join(lines)


@tool("TRADE HINT for a symbol: 5m/15m/30m/1h/1d trend lean + the AI reading the latest NEWS and judging "
      "up/down impact, blended into one honest hint. NOT a prediction and NOT financial advice.",
      {"symbol": ("string", "e.g. GOLD, EURUSD, SILVER")})
def trade_hint(symbol="GOLD"):
    return combined_text(combined_hint(symbol))
