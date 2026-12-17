"""
AI TRADING IDEA card - one clear card per symbol, like a trading-app "AI idea":

    headline  ·  news sources  ·  BUY / SELL / WAIT  ·  agreement score
    Overview        (what the NEWS says and why it matters)
    AI trading idea (what the CHART says: value, levels, plan, where the idea is wrong)
    What to put     (entry, stop-loss, take-profits, reward:risk, risk of the smallest lot)

Everything is computed from real candles + the latest headlines (tools.chart_reader + tools.signals). The AI
brain only WRITES the headline / overview / idea in plain English from those facts (it may not invent numbers);
if the brain is offline, a plain template is used.

HONEST: the "agreement" score is how many of 4 checks agree (trend, news, price location, reward:risk). It is NOT
the chance of winning. This is not a prediction and not advice; most retail traders lose.
"""
import datetime as dt
import html
import json
import re

from tools.registry import tool

GREEN, RED, GREY, ORANGE = "#2fcf7a", "#ff5c6c", "#9aa0aa", "#ffb02e"

DISCLAIMER = ("This is an AI trading idea, not financial advice. Use it as a suggestion, not a rule. The agreement "
              "score shows how many checks agree — it is NOT the chance of winning. News can flip price instantly "
              "and most retail traders lose. Demo / micro lots only; never risk money you can't lose.")

# units of the instrument in the smallest lot (0.01) - approximate, brokers differ
_UNITS_MIN_LOT = {"GOLD": 1.0, "SILVER": 50.0}


# ------------------------------------------------------------------ small helpers
def _sources(headlines, limit=4):
    out = []
    for h in headlines or []:
        m = re.search(r"\[([^\]]+)\]", h)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out[:limit]


def _clean_headline(h):
    """'10:00 [FXStreet] Gold steadies' -> 'Gold steadies'."""
    return re.sub(r"^\s*\d{1,2}:\d{2}\s*", "", re.sub(r"\[[^\]]+\]\s*", "", h or "")).strip()


def _ticket(ch, plan, account_usd):
    """The 'what to put' order ticket from the plan. Lot risk is for the SMALLEST lot (0.01)."""
    key = ch["key"]
    f = ch["fmt"]
    entry, stop, tp1 = plan["entry"], plan["stop"], plan["target"]
    risk = abs(entry - stop)
    sign = 1 if plan["dir"] == "UP" else -1
    tp2 = entry + sign * max(2.0 * risk, abs(tp1 - entry) * 1.5)
    zone_lo, zone_hi = min(plan["zone"]), max(plan["zone"])
    if plan["in_zone"]:
        entry_txt = f"Now (price is inside the zone {f(zone_lo)} – {f(zone_hi)})"
    else:
        entry_txt = f"Wait for a pullback into {f(zone_lo)} – {f(zone_hi)} (limit order)"
    usd_quoted = key in _UNITS_MIN_LOT or key.endswith("USD")
    risk_usd = pct = None
    if usd_quoted and risk > 0:
        risk_usd = risk * _UNITS_MIN_LOT.get(key, 1000.0)
        pct = risk_usd / account_usd * 100.0 if account_usd else None
    warn = ""
    if pct is not None and pct > 2.0:
        warn = (f"Even the smallest lot risks ~{pct:.1f}% of ${account_usd:.0f} here. Do NOT raise the lot size — "
                "consider skipping this one.")
    return {"side": "BUY" if plan["dir"] == "UP" else "SELL", "entry_txt": entry_txt, "stop": f(stop),
            "tp1": f(tp1), "tp2": f(tp2), "rr": plan["rr"], "min_lot": "0.01", "risk_usd": risk_usd, "risk_pct": pct,
            "account": account_usd, "warn": warn,
            "time_stop": (dt.datetime.now() + dt.timedelta(hours=1)).strftime("%H:%M")}


def _ai_write(facts):
    """Ask the brain for {headline, overview, idea} written ONLY from the facts. Returns dict or None."""
    try:
        from core.llm import main_brain, strip_think
        sysmsg = (
            "You write a short trading idea card from FACTS only, for a SCALPER who wants to be out within 1 hour. Never invent numbers, levels, news or events; "
            "use only what is given. The story and overview must agree with the Verdict and any WARNING / NO-TRADE WINDOW fact (never call it a calm range if a trade is suggested without saying why). Never promise profit; say 'could' or 'watch', never 'will'. Reply with ONLY "
            'compact JSON: {"story":"2 short sentences: what today news was, what price DID after it (use the given '
            'results), and what that means for the next move","headline":"<=12 words","overview":"3-4 sentences: what the news says and why it '
            'matters for the price","idea":"3-4 sentences: what the chart shows using the given levels, the plan, '
            'and the level that would invalidate it"}.')
        r = main_brain().chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": facts}])
        raw = strip_think(r.get("content", "") or "")
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return None
        d = json.loads(m.group(0))
        out = {k: str(d.get(k, "")).strip() for k in ("headline", "overview", "idea", "story")}
        return out if all(out[k] for k in ("headline", "overview", "idea")) else None
    except Exception:
        return None



# ------------------------------------------------------------------ news timeline (what happened -> what price did)
def _bars_epoch(symbol):
    """[(epoch_seconds, close)] from SuperAI's own get_bars (returns (DataFrame, source), index = UTC)."""
    from tools import market as M
    df, _src = M.get_bars(symbol, "M5", 400)
    return [(int(ts.timestamp()), float(c)) for ts, c in zip(df.index, df["close"])]


def _close_at(bars, t):
    last = None
    for bt, c in bars:
        if bt <= t:
            last = c
        else:
            break
    return last



_REL = {
    "EURUSD": (("euro", "eur/", "eurusd", "ecb", "lagarde"),
               ("euro", "eur/", "eurusd", "ecb", "lagarde", "dollar", "usd", "greenback", "fed", "powell", "fomc",
                "cpi", "payroll", "nfp", "inflation", "treasury", "yield", "tariff"),
               ("silver", "xag", "gold", "xau", "crude", "oil", "aramco", "wheat", "bitcoin", "crypto", "copper",
                "nasdaq", "s&p", "stocks")),
    "GOLD": (("gold", "xau", "bullion"),
             ("gold", "xau", "bullion", "dollar", "yield", "fed", "safe haven", "safe-haven", "powell", "fomc", "cpi"),
             ("silver", "xag", "crude", "oil", "aramco", "wheat", "bitcoin", "crypto", "copper")),
}


def _relevant(key, title):
    """True if the headline is really about this symbol (drops silver / oil / stocks news for EUR/USD, etc.)."""
    rule = _REL.get(key)
    if not rule:
        return True
    strong, include, exclude = rule
    t = (title or "").lower()
    if any(x in t for x in exclude) and not any(x in t for x in strong):
        return False
    return any(x in t for x in include)


def event_watch(symbol):
    """High-impact events for this symbol's currencies: {"blocked": [...], "soon": [...], "next": [...]} of dicts
    {text, mins}. 'blocked' = inside the +-30 minute no-trade window. Never raises."""
    out = {"blocked": [], "soon": [], "next": []}
    try:
        import time as _t
        from tools import market as M
        try:
            M._ensure_data(news=False)
        except Exception:
            pass
        ccys = M.symbols().get(M._key(symbol), {}).get("ccy", ["USD"])
        now = _t.time()
        for title, ccy, t, _imp, fc, _prev in M._events(0.5, 24, ("High",), ccys):
            mins = int((t - now) / 60)
            when = dt.datetime.fromtimestamp(t, M.TZ).strftime("%H:%M")
            lab = (f"{ccy} {title} at {when} Dubai" + (f" (forecast {fc})" if fc else ""))
            d = {"text": lab, "mins": mins}
            if abs(mins) <= 30:
                out["blocked"].append(d)
            elif 30 < mins <= 90:
                out["soon"].append(d)
            elif mins > 90:
                out["next"].append(d)
    except Exception:
        pass
    return out


def _mins_txt(m):
    if m < 0:
        return f"{-m} min ago"
    return f"in {m // 60}h{m % 60:02d}m" if m >= 60 else f"in {m} min"


def news_timeline(symbol, hours=24, max_items=8, react_min=60):
    """Today's headlines (from SuperAI's own news store), oldest first, each with what price did 5 min / 15 min /
    1 hour AFTER it. Returns {"items":[...], "net_pct":float|None, "ups":n, "downs":n}. Never raises."""
    res = {"items": [], "net_pct": None, "ups": 0, "downs": 0, "quiet_extra": 0, "total": 0}
    try:
        import time as _t
        from tools import market as M
        try:
            bars = _bars_epoch(symbol)
        except Exception:
            bars = []
        last_t = bars[-1][0] if bars else 0
        kw = M.symbols().get(M._key(symbol), {}).get("kw") or [symbol.lower()]
        rows = sorted(M._news(kw, hours, 120), key=lambda r: r[0])          # (pub, src, title, link, hits)
        seen, items = set(), []
        for pub, src, title, _link, hits in rows:
            key = (title or "").lower()[:50]
            if not title or key in seen or not _relevant(M._key(symbol), title):
                continue
            seen.add(key)
            when = dt.datetime.fromtimestamp(pub, M.TZ)
            label = when.strftime("%H:%M") if (_t.time() - pub) < 20 * 3600 else when.strftime("%a %H:%M")
            it = {"time": label, "pub": pub, "title": title.strip(), "source": src, "hits": hits,
                  "move_pct": None, "dir": None, "m5": None, "m15": None, "m60": None}
            c0 = _close_at(bars, pub) if bars else None
            for k, mins in (("m5", 5), ("m15", 15), ("m60", react_min)):
                tt = pub + mins * 60
                if c0 and tt <= last_t:
                    c1 = _close_at(bars, tt)
                    if c1:
                        it[k] = (c1 - c0) / c0 * 100.0
            best = it["m60"] if it["m60"] is not None else it["m15"] if it["m15"] is not None else it["m5"]
            if best is not None:
                it["move_pct"] = best
                it["dir"] = "UP" if best > 0.03 else "DOWN" if best < -0.03 else "FLAT"
            items.append(it)
        movers = [i for i in items if i["dir"] in ("UP", "DOWN")][-6:]
        quiet = [i for i in items if i["dir"] not in ("UP", "DOWN")]
        shown_quiet = quiet[-2:]
        res["quiet_extra"] = max(0, len(quiet) - len(shown_quiet))
        res["total"] = len(items)
        res["items"] = sorted(movers + shown_quiet, key=lambda i: i["pub"])[-max_items:]
        res["ups"] = sum(1 for i in res["items"] if i["dir"] == "UP")
        res["downs"] = sum(1 for i in res["items"] if i["dir"] == "DOWN")
        if len(bars) > 1:
            first = _close_at(bars, last_t - hours * 3600) or bars[0][1]
            res["net_pct"] = (bars[-1][1] - first) / first * 100.0
    except Exception:
        pass
    return res


def _story_fallback(name, tl, news_dir):
    n = len(tl["items"])
    if not n:
        return "No fresh headlines today, so price is moving on technicals alone."
    bits = [f"{n} headline(s) today."]
    if tl["ups"] or tl["downs"]:
        bits.append(f"After them price rose {tl['ups']}x and fell {tl['downs']}x within an hour.")
    if tl["net_pct"] is not None:
        bits.append(f"Net move over the day: {tl['net_pct']:+.2f}%.")
    bits.append(f"Current news pressure on {name}: {(news_dir or 'neutral').lower()}.")
    return " ".join(bits)


# ------------------------------------------------------------------ build
def build_idea(symbol, news=None, ai=True, account_usd=None):
    from tools import chart_reader as CR
    from tools import signals as S
    if account_usd is None:
        try:
            from core.config import config
            account_usd = float(config.get("widget_account_usd", 100) or 100)
        except Exception:
            account_usd = 100.0

    ch = CR.read_chart(symbol)
    h = S.combined_hint(symbol, news=news)
    f = ch["fmt"]
    price, atr = ch["price"], ch["atr"]
    ni = h.get("news") or {}
    heads = ni.get("headlines") or []
    tech_dir = "UP" if h["lean"].startswith("LEAN UP") else "DOWN" if h["lean"].startswith("LEAN DOWN") else None
    direction = CR._dir_of(h.get("combined"))
    plan = (CR.grade_plan(direction, price, atr, ch["sup"], ch["res"], ch["vp"], ch["pos"], tech_dir, ni.get("dir"))
            if direction else None)

    trade = bool(plan and plan["grade"] in ("A", "B", "C"))
    side = ("BUY" if plan["dir"] == "UP" else "SELL") if trade else "WAIT"
    points = plan["points"] if plan else 0
    ticket = _ticket(ch, plan, account_usd) if trade else None

    # ---- facts for the writer (and for the template fallback)
    v = ch["vp"]
    facts = [f"Instrument: {ch['name']}, price {f(price)}",
             f"Verdict: {side}" + (f", grade {plan['grade']} ({points}/4 checks agree)" if plan else ""),
             f"Trend lean: {h['lean']}",
             f"News read: {ni.get('dir','?')} / {ni.get('impact','?')} impact — {ni.get('why','')}"]
    for x in heads[:6]:
        facts.append(f"Headline: {_clean_headline(x)}")
    if v:
        facts.append(f"Fair-value band {f(v['val'])} – {f(v['vah'])}, most-traded price {f(v['poc'])}; "
                     f"price is {CR.value_word(price, v)}")
    facts.append(f"20-day range position: {CR.zone_word(ch['pos'])}")
    if ch["sup"]:
        facts.append(f"Nearest support {f(ch['sup'][0])} ({ch['sup'][1]})")
    if ch["res"]:
        facts.append(f"Nearest resistance {f(ch['res'][0])} ({ch['res'][1]})")
    if ticket:
        facts.append(f"Plan: {ticket['side']}; {ticket['entry_txt']}; stop (idea wrong beyond) {ticket['stop']}; "
                     f"first target {ticket['tp1']}; reward:risk {ticket['rr']:.1f}")
    else:
        facts.append("Plan: no clean trade — wait.")
    tl = news_timeline(symbol)
    for it in tl["items"]:
        res_txt = ("price then " + it["dir"].lower() + f" {it['move_pct']:+.2f}% in 1h") if it["dir"] else "too recent to judge"
        facts.append(f"Today {it['time']}: {it['title']} -> {res_txt}")
    if tl["net_pct"] is not None:
        facts.append(f"Net price change over 24h: {tl['net_pct']:+.2f}%")

    ew = event_watch(symbol)
    for d in ew["blocked"]:
        facts.append(f"NO-TRADE WINDOW NOW: {d['text']} ({_mins_txt(d['mins'])})")
    for d in ew["soon"] + ew["next"][:2]:
        facts.append(f"Upcoming high-impact news: {d['text']} ({_mins_txt(d['mins'])})")
    tfs = [r for r in (h.get("rows") or []) if r.get("dir")]
    if tfs:
        facts.append("Timeframe trends: " + ", ".join(f"{r['tf']} {r['dir']} ({r.get('score', 0):+d})" for r in tfs))
    counter = ""
    if trade and tfs:
        want = "UP" if plan["dir"] == "UP" else "DOWN"
        bigger = [r for r in tfs if str(r["tf"]).lower() in ("1d", "d1", "daily", "1h", "h1")]
        against = [r for r in bigger if r["dir"] not in (want, "NA") and r["dir"] != "FLAT"]
        if against and tfs[-1]["dir"] not in (want, "NA"):
            counter = ("The daily trend is AGAINST this idea, so treat it as a short counter-trend move: smaller size, "
                       "take profit early.")
            facts.append("WARNING: " + counter)
    facts.append("The story and overview MUST agree with the verdict above and mention any warning.")

    written = _ai_write("\n".join(facts)) if ai else None

    # ---- template fallback (no brain)
    top = _clean_headline(heads[0]) if heads else ""
    headline = (written or {}).get("headline") or top or f"{ch['name']}: {side}"
    overview = (written or {}).get("overview") or (
        (f"News read: {ni.get('dir','NEUTRAL')} ({ni.get('impact','low')} impact) — {ni.get('why','')}. "
         + ("Latest: " + "; ".join(_clean_headline(x) for x in heads[:3]) + "." if heads else
            "No fresh headlines in the last hours."))
    )
    if written and written.get("idea"):
        idea_txt = written["idea"]
    else:
        bits = [f"Price {f(price)} is {value_word_plain(CR, price, v)} and in the {CR.zone_word(ch['pos']).split(' (')[0].lower()}."]
        if ch["sup"] and ch["res"]:
            bits.append(f"Support sits at {f(ch['sup'][0])}, resistance at {f(ch['res'][0])}.")
        if ticket:
            bits.append(f"The idea is a {ticket['side'].lower()} that is wrong beyond {ticket['stop']}.")
        else:
            bits.append("Trend and news do not agree enough for a clean idea — better to wait.")
        idea_txt = " ".join(bits)

    story = (written or {}).get("story") or _story_fallback(ch["name"], tl, ni.get("dir"))
    label = (f"{'LEAN UP' if plan['dir']=='UP' else 'LEAN DOWN'} · grade {plan['grade']} ({points}/4)"
             if trade else "WAIT — no clean edge")
    return {"symbol": ch["key"], "name": ch["name"], "price": f(price), "headline": headline,
            "sources": _sources(heads), "side": side, "points": points,
            "grade": plan["grade"] if plan else "WAIT", "overview": overview, "idea": idea_txt,
            "ticket": ticket, "timeline": tl, "story": story, "events": ew, "counter": counter, "label": label, "ai": bool(written), "time": dt.datetime.now().strftime("%H:%M"),
            "source": ch.get("source", "")}


def value_word_plain(CR, price, v):
    if not v:
        return "of unknown value"
    w = CR.value_word(price, v)
    return w.split(" (")[0].lower().replace("below value", "below the fair-value band") \
        .replace("above value", "above the fair-value band").replace("inside value", "inside the fair-value band")


# ------------------------------------------------------------------ render
def _timeline_html(i):
    e = html.escape
    tl = i.get("timeline") or {"items": []}
    rows = ""
    for it in tl["items"]:
        c = GREEN if it["dir"] == "UP" else RED if it["dir"] == "DOWN" else GREY
        arrow = "▲" if it["dir"] == "UP" else "▼" if it["dir"] == "DOWN" else "•"
        mv = f"{it['move_pct']:+.2f}%" if it["move_pct"] is not None else "new"
        fm = lambda x: "–" if x is None else f"{x:+.2f}"
        mv_detail = f" <span style='color:#6b7280'>(5m {fm(it.get('m5'))} · 15m {fm(it.get('m15'))} · 1h {fm(it.get('m60'))})</span>"
        title = it["title"] if len(it["title"]) <= 70 else it["title"][:67] + "…"
        rows += (f"<tr><td style='color:#9aa0aa'>{e(it['time'])}&nbsp;</td>"
                 f"<td style='color:{c}'><b>{arrow} {mv}</b>&nbsp;&nbsp;</td><td>{e(title)}{mv_detail}</td></tr>")
    table = (f"<table cellspacing='0' cellpadding='2'>{rows}</table>"
             "<p style='color:#6b7280;font-size:11px'>% = price change after each headline: 5 min, 15 min and 1 hour later (– = not yet).</p>") if rows else ""
    qx = tl.get("quiet_extra", 0)
    note = ""
    if rows and not (tl.get("ups") or tl.get("downs")):
        note = "<p style='color:#9aa0aa'>Price did not react to today's news (all moves under 0.03%).</p>"
    elif qx:
        note = f"<p style='color:#6b7280;font-size:11px'>+ {qx} other headlines: price barely moved after them.</p>"
    return f"<p><b>{e(i.get('story',''))}</b></p>{table}{note}"


def card_html(i):
    e = html.escape
    col = GREEN if i["side"] == "BUY" else RED if i["side"] == "SELL" else GREY
    arrow = "▲" if i["side"] == "BUY" else "▼" if i["side"] == "SELL" else "•"
    bars = "".join(f"<span style='color:{ORANGE if k < i['points'] else '#2c3346'}'>▮</span>" for k in range(4))
    chips = "&nbsp; ".join(f"<span style='background-color:#1b2130;color:#d4d7dd'>&nbsp;{e(s)}&nbsp;</span>"
                           for s in i["sources"]) or "<span style='color:#6b7280'>no fresh headlines</span>"
    t = i["ticket"]
    if t:
        rows = [("Order", f"<b style='color:{col}'>{t['side']}</b>"),
                ("Entry", e(t["entry_txt"])),
                ("Stop-loss", f"<span style='color:{RED}'>{e(t['stop'])}</span> &nbsp;(idea is wrong beyond this)"),
                ("Take-profit 1", f"<span style='color:{GREEN}'>{e(t['tp1'])}</span>"),
                ("Take-profit 2", f"<span style='color:{GREEN}'>{e(t['tp2'])}</span>"),
                ("Reward : risk", f"{t['rr']:.1f} : 1" + ("  <span style='color:#ffb02e'>(poor)</span>" if t["rr"] < 1.5 else ""))]
        rows.append(("Time-stop", f"if neither TP nor stop is hit by <b>{e(t['time_stop'])}</b> (1 hour), close it — "
                                  "scalp ideas go stale fast"))
        if t["risk_usd"] is not None:
            rows.append(("Smallest lot", f"{t['min_lot']} lot ≈ ${t['risk_usd']:.2f} at risk "
                                         f"({t['risk_pct']:.1f}% of ${t['account']:.0f})"))
        else:
            rows.append(("Smallest lot", f"{t['min_lot']} lot — check the risk in the Risk tab"))
        ticket_html = "<table cellspacing='0' cellpadding='3'>" + "".join(
            f"<tr><td style='color:#9aa0aa'>{a}&nbsp;&nbsp;</td><td>{b}</td></tr>" for a, b in rows) + "</table>"
        if t["warn"]:
            ticket_html += f"<p style='color:{ORANGE}'>⚠ {e(t['warn'])}</p>"
    else:
        ticket_html = ("<p style='color:#9aa0aa'>Nothing to place right now — wait. Come back when trend and news "
                       "agree and price reaches a clear level.</p>")
    ew = i.get("events") or {"blocked": [], "soon": [], "next": []}
    banner = ""
    for d in ew["blocked"]:
        banner += (f"<p style='background-color:#3a1218;color:{RED}'><b>⛔ NEWS WINDOW: {e(d['text'])} ({e(_mins_txt(d['mins']))}). "
                   "No new trades from 30 min before to 30 min after — spread and price can jump.</b></p>")
    for d in ew["soon"]:
        banner += (f"<p style='background-color:#3a2a0e;color:{ORANGE}'><b>⚠ Big news soon: {e(d['text'])} "
                   f"({e(_mins_txt(d['mins']))}). Better not to open a new trade before it.</b></p>")
    nxt = "".join(f"<li>{e(d['text'])} — {e(_mins_txt(d['mins']))}</li>" for d in ew["next"][:3])
    nxt_html = f"<h3>Coming next</h3><ul>{nxt}</ul>" if nxt else ""
    counter_html = f"<p style='color:{ORANGE}'>⚠ {e(i['counter'])}</p>" if i.get("counter") else ""
    return (
        f"<div style='font-size:13px;color:#d4d7dd'>"
        f"<table width='100%'><tr><td><b style='font-size:15px'>✦ AI trading idea</b></td>"
        f"<td align='right' style='color:#9aa0aa'>{e(i['name'])} {e(i['price'])} · {e(i['time'])}</td></tr></table>"
        f"<p style='color:#9aa0aa'>{e(i['headline'])}</p>"
        f"<table width='100%' cellpadding='4'><tr>"
        f"<td>{chips}</td>"
        f"<td align='center'><b style='font-size:16px;color:{col}'>{arrow} {i['side'].title()}</b></td>"
        f"<td align='right'>{bars} &nbsp;<b style='color:{ORANGE}'>{i['points']}/4</b> agree</td></tr></table>"
        f"{banner}"
        f"<h3>What happened today</h3>{_timeline_html(i)}{nxt_html}"
        f"<h3>Overview</h3><p>{e(i['overview'])}</p>"
        f"<h3>AI trading idea</h3><p>{e(i['idea'])}</p>{counter_html}"
        f"<h3>What to put</h3>{ticket_html}"
        f"<p style='color:#6b7280;font-size:11px'>{e(DISCLAIMER)}</p>"
        f"</div>")


def idea_text(i):
    lines = [f"AI TRADING IDEA — {i['name']} {i['price']}  ({i['time']})", i["headline"],
             f"Verdict: {i['side']}   Agreement: {i['points']}/4  (not a win probability)",
             f"News sources: {', '.join(i['sources']) or 'none'}", "",
             "What happened today:", i.get("story", "")] + [
                 f"  {it['time']}  {(it['dir'] or 'new'):5} {('%+.2f%%' % it['move_pct']) if it['move_pct'] is not None else ''}  {it['title']}  (5m/15m/1h: {'/'.join('-' if it.get(k) is None else '%+.2f' % it[k] for k in ('m5','m15','m60'))})"
                 for it in (i.get("timeline") or {}).get("items", [])] + ["",
             "Overview:", i["overview"], "", "AI trading idea:", i["idea"], "", "What to put:"]
    t = i["ticket"]
    if t:
        lines += [f"  {t['side']}  |  Entry: {t['entry_txt']}", f"  Stop-loss: {t['stop']}   TP1: {t['tp1']}   TP2: {t['tp2']}"
                  f"   Reward:risk {t['rr']:.1f}:1"]
        lines.append(f"  Time-stop: close by {t['time_stop']} (1 hour) if nothing hit")
        if t["risk_usd"] is not None:
            lines.append(f"  Smallest lot {t['min_lot']} ≈ ${t['risk_usd']:.2f} at risk ({t['risk_pct']:.1f}% of ${t['account']:.0f})")
        if t["warn"]:
            lines.append("  ⚠ " + t["warn"])
    else:
        lines.append("  Nothing right now — wait.")
    ew = i.get("events") or {}
    if ew.get("blocked") or ew.get("soon"):
        lines += [""] + [f"⛔ NEWS WINDOW: {d['text']} ({_mins_txt(d['mins'])}) - no new trades" for d in ew.get("blocked", [])] + \
                 [f"⚠ Big news soon: {d['text']} ({_mins_txt(d['mins'])})" for d in ew.get("soon", [])]
    if i.get("counter"):
        lines += ["", "⚠ " + i["counter"]]
    lines += ["", DISCLAIMER]
    return "\n".join(lines)


@tool("AI TRADING IDEA card for a symbol: news overview + chart-based idea (where the value is) + what to put "
      "(entry, stop-loss, take-profits, reward:risk, smallest-lot risk) + an agreement score. NOT a prediction "
      "and NOT advice.",
      {"symbol": ("string", "e.g. EURUSD, GOLD, SILVER")})
def trading_idea(symbol="EURUSD"):
    return idea_text(build_idea(symbol))
