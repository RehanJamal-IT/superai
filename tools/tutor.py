"""
Forex School - SuperAI teaches forex step by step, from zero to a solid trading plan.
Lessons use LIVE prices from the market tools as examples, end with a short quiz,
and your progress is saved in SuperAI\\data\\forex_progress.json.
"""
import datetime as dt
import json
import os

from core.config import DATA_DIR
from tools.registry import tool

PROGRESS = os.path.join(DATA_DIR, "forex_progress.json")

LESSONS = [
    # ---------------- Level 1: How forex really works
    ("1.1", "What forex really is",
     "Currencies are traded in pairs (EUR/USD = how many dollars 1 euro costs). Who trades: banks, companies, "
     "central banks, funds, retail traders. ~7.5 trillion USD per day, open 24h Mon-Fri. Why prices move: "
     "supply and demand driven by interest rates, economy, risk mood. Base vs quote currency. Buy = you think the "
     "first currency will get stronger."),
    ("1.2", "Pips, lots and how profit/loss is calculated",
     "Pip = 0.0001 for EUR/USD (0.01 for JPY pairs; gold moves in 0.01 cents, $1 = 100 points). Lot sizes: "
     "1 standard = 100,000 units (~$10 per pip on EUR/USD), 0.1 mini (~$1/pip), 0.01 micro (~$0.10/pip). "
     "Gold: 1 lot = 100 oz, so a $1 move = $100. Work through a real example with the live price."),
    ("1.3", "Brokers, spread, commission and swap",
     "Bid/ask and the spread = broker's main cost to you. Commission on raw/ECN accounts (like Pepperstone Razor). "
     "Market maker vs STP/ECN. Swap = overnight interest when holding positions. Slippage in fast news. "
     "How to check your real trading cost per trade."),
    ("1.4", "Leverage and margin - the double-edged sword",
     "Leverage 1:30 / 1:100 / 1:500 - you control a big position with a small deposit. Margin, free margin, "
     "margin level, margin call and stop-out. Show how 1:500 can wipe an account in one move. Why low effective "
     "leverage (use of maybe 1:5 to 1:10 of real exposure) keeps traders alive."),
    ("1.5", "The honest truth about retail trading",
     "Regulated brokers must publish it: most retail CFD accounts (roughly 60-80%) lose money. Why: over-leverage, "
     "no stop-loss, revenge trading, no plan, too many trades, chasing 'signals'. What the minority who survive do "
     "differently: small risk, a tested plan, journal, patience. No system wins every trade; no one sees the future."),
    ("1.6", "Market sessions and the best times to trade",
     "Sydney, Tokyo, London, New York sessions in Dubai time. London-New York overlap = most volume. Quiet Asian "
     "session ranges. Weekend gaps. Use market_timing to show real hourly volatility for EUR/USD and gold."),
    # ---------------- Level 2: Reading the chart
    ("2.1", "Candlesticks and timeframes",
     "What a candle shows (open, high, low, close). Bullish/bearish candles, wicks = rejection. Key patterns: "
     "pin bar, engulfing, doji, inside bar. Timeframes M5 to D1 and top-down analysis (higher TF decides direction)."),
    ("2.2", "Trend, support and resistance",
     "Higher highs/higher lows = uptrend. Support/resistance zones (not exact lines), role reversal (old resistance "
     "becomes support), breakouts vs fake-outs. Use market_overview levels on the live chart as the example."),
    ("2.3", "Indicators: moving averages, RSI, MACD, ATR",
     "EMA 20/50/200 for trend direction, RSI for momentum and overbought/oversold (and why 'overbought' is not a sell "
     "signal in a strong trend), MACD for momentum shifts, ATR for volatility and stop distance. Indicators lag price."),
    ("2.4", "Chart patterns and price action setups",
     "Double top/bottom, head and shoulders, triangles, flags, channels. Pullback-to-support in a trend, "
     "breakout-and-retest. How to define entry, stop-loss and target for each."),
    # ---------------- Level 3: Why prices move (fundamentals)
    ("3.1", "Interest rates and central banks",
     "Fed, ECB, BoE, BoJ. Higher rates attract money -> stronger currency. Rate expectations matter more than the "
     "decision itself. Hawkish vs dovish. Why a Fed speech can move EUR/USD and gold."),
    ("3.2", "Economic news: NFP, CPI, GDP, PMI",
     "What each report measures, forecast vs actual, why the 'surprise' moves price. Use economic_calendar for this "
     "week's real events and news_impact to show how past events moved EUR/USD and gold."),
    ("3.3", "Gold, silver and commodities (wheat)",
     "Gold: safe haven, inverse to US dollar and real yields, central-bank buying. Silver: part precious, part "
     "industrial (solar, electronics), more volatile. Wheat: weather, harvests, Black Sea exports, USDA reports, "
     "seasonality. Contract sizes and why commodities can gap."),
    ("3.4", "Risk-on / risk-off and market sentiment",
     "When fear rises money goes to USD, JPY, CHF, gold. Stocks and commodity currencies (AUD, NZD, CAD) fall. "
     "Reading headlines: use market_news to classify today's headlines as risk-on or risk-off."),
    # ---------------- Level 4: Risk management (the part that decides survival)
    ("4.1", "Position sizing - the 1% rule",
     "Risk a fixed small % of the account per trade (0.5-2%). Lot size = risk amount / (stop distance x value per "
     "point). Practise with position_size_calculator on real numbers."),
    ("4.2", "Stop-loss, take-profit and risk-reward",
     "Where to put a stop (beyond structure, using ATR), never moving it further away. Risk-reward 1:2 means you can "
     "be right only 40% of the time and still profit. Win rate x average win vs loss rate x average loss."),
    ("4.3", "Drawdown and the maths of losing",
     "Losing 50% needs +100% to recover. Max daily/weekly loss limits. Why small consistent risk beats big bets. "
     "Correlation: EUR/USD long + gold long = both are 'short dollar', so risk doubles."),
    ("4.4", "Trading psychology",
     "Fear, greed, FOMO, revenge trading, overtrading. Rules: fixed plan, stop after X losses, no trading during "
     "high-impact news without a plan, take breaks. Why automation (a bot) helps with discipline but not with a bad plan."),
    # ---------------- Level 5: Building your own system
    ("5.1", "Writing a trading plan",
     "Markets, timeframes, sessions, exact entry rules, stop rules, targets, risk %, max trades per day, news rules. "
     "Help the student write his own one-page plan and save it to a file."),
    ("5.2", "Backtesting and the trading journal",
     "Test the plan on past data (MT5 Strategy Tester or data tools) before real money. Needed sample: 50-100 trades. "
     "Journal every trade: reason, screenshot, result, emotion. Review weekly."),
    ("5.3", "Demo -> small live -> scale up",
     "Trade the plan on demo for 1-3 months, then the smallest live size, and scale only after consistent results. "
     "Signs a strategy stopped working. How trading bots (EAs) fit in and what to check before trusting one."),
]


def _load():
    try:
        return json.load(open(PROGRESS, encoding="utf-8"))
    except Exception:
        return {"done": {}, "notes": []}


def _save(p):
    json.dump(p, open(PROGRESS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


@tool("Forex School: get a lesson to teach. lesson='next' gives the next unfinished lesson, 'list' shows the whole "
      "course with progress, or a number like '2.3'. Teach it simply, step by step, with LIVE examples from the "
      "market tools, check understanding, then give a short quiz.",
      {"lesson": ("string", "'next' (default), 'list', or a lesson number like '1.2'")})
def forex_lesson(lesson="next"):
    p = _load()
    if lesson == "list":
        lines = ["FOREX SCHOOL - course (✓ = finished):"]
        for num, title, _ in LESSONS:
            d = p["done"].get(num)
            lines.append(f"  {'✓' if d else '·'} {num} {title}" + (f"  (quiz {d['score']})" if d and d.get("score") else ""))
        lines.append(f"Progress: {len(p['done'])}/{len(LESSONS)} lessons")
        return "\n".join(lines)
    if lesson in ("", "next", None):
        pick = next((l for l in LESSONS if l[0] not in p["done"]), None)
        if not pick:
            return "All lessons finished! Suggest a review quiz, or help him write and backtest his trading plan."
    else:
        pick = next((l for l in LESSONS if l[0] == str(lesson).strip()), None)
        if not pick:
            return f"No lesson '{lesson}'. Use forex_lesson('list')."
    num, title, content = pick
    return (f"LESSON {num}: {title}\n\nWhat to teach:\n{content}\n\n"
            "HOW TO TEACH: explain in simple words (use the language the student writes in), one idea at a time, "
            "use a live example (market_overview / economic_calendar / market_timing) where it helps, show the "
            "numbers, then ask 3 short quiz questions. When he answers, check them kindly and call "
            f"forex_progress(lesson='{num}', score='x/3').")


@tool("Save Forex School progress after a lesson/quiz, or add a personal note to remember.",
      {"lesson": ("string", "lesson number, e.g. '1.2'"), "score": ("string", "quiz result like '2/3'"),
       "note": ("string", "optional note, e.g. 'confused about margin level'")})
def forex_progress(lesson="", score="", note=""):
    p = _load()
    if lesson:
        p["done"][lesson] = {"score": score, "date": dt.date.today().isoformat()}
    if note:
        p["notes"].append({"date": dt.date.today().isoformat(), "note": note})
    _save(p)
    nxt = next((f"{n} {t}" for n, t, _ in LESSONS if n not in p["done"]), "course complete")
    return f"Saved. Finished {len(p['done'])}/{len(LESSONS)}. Next lesson: {nxt}"


CONTRACT = {"EURUSD": 100000, "GBPUSD": 100000, "AUDUSD": 100000, "NZDUSD": 100000,
            "XAUUSD": 100, "GOLD": 100, "XAGUSD": 5000, "SILVER": 5000}


@tool("Position size calculator: how many lots to trade so a stop-loss hit loses only X% of the account. "
      "Works for USD-quoted symbols (EURUSD, GBPUSD, AUDUSD, XAUUSD/GOLD, XAGUSD/SILVER).",
      {"balance": ("number", "account balance in USD"), "risk_percent": ("number", "e.g. 1 for 1%"),
       "entry": ("number", "entry price"), "stop_loss": ("number", "stop-loss price"),
       "symbol": ("string", "EURUSD, XAUUSD ...")})
def position_size_calculator(balance, risk_percent, entry, stop_loss, symbol="EURUSD"):
    sym = symbol.upper().replace("/", "")
    size = CONTRACT.get(sym)
    try:
        from tools.market import _mt5, _mt5_name, _key
        mt5 = _mt5()
        name = _mt5_name(_key(sym)) if mt5 else None
        if name:
            size = mt5.symbol_info(name).trade_contract_size or size
    except Exception:
        pass
    if not size:
        return f"Unknown contract size for {symbol}. Supported: {', '.join(CONTRACT)}."
    risk_amt = float(balance) * float(risk_percent) / 100
    dist = abs(float(entry) - float(stop_loss))
    if dist == 0:
        return "Entry and stop-loss cannot be the same."
    loss_per_lot = dist * size
    lots = risk_amt / loss_per_lot
    pips = dist / 0.0001 if size == 100000 else None
    step = int(lots * 100) / 100
    warn = ""
    if step < 0.01:
        step = 0.01
        warn = (f"\nWARNING: even the smallest size 0.01 lots risks ${0.01 * loss_per_lot:,.2f} "
                f"({0.01 * loss_per_lot / float(balance) * 100:.2f}% of the account) - use a closer stop or skip this trade.")
    return (f"{symbol}: risk {risk_percent}% of ${float(balance):,.2f} = ${risk_amt:,.2f}\n"
            f"Stop distance {dist:g}" + (f" ({pips:.1f} pips)" if pips else "") +
            f" -> loss per 1.00 lot = ${loss_per_lot:,.2f}\n"
            f"Exact size {lots:.3f} lots -> TRADE {step:.2f} lots (rounded down)\n"
            f"Check: {step:.2f} lots x ${loss_per_lot:,.2f} = ${step * loss_per_lot:,.2f} lost if the stop is hit." + warn)
