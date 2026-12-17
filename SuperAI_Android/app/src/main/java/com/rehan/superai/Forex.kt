package com.rehan.superai

// Forex School course - same 21 lessons as SuperAI desktop.
data class Lesson(val num: String, val title: String, val content: String)

val LESSONS = listOf(
    Lesson("1.1", "What forex really is", "Currencies are traded in pairs (EUR/USD = how many dollars 1 euro costs). Who trades: banks, companies, central banks, funds, retail traders. ~7.5 trillion USD per day, open 24h Mon-Fri. Why prices move: supply and demand driven by interest rates, economy, risk mood. Base vs quote currency. Buy = you think the first currency will get stronger."),
    Lesson("1.2", "Pips, lots and how profit/loss is calculated", "Pip = 0.0001 for EUR/USD (0.01 for JPY pairs; gold moves in 0.01 cents, \$1 = 100 points). Lot sizes: 1 standard = 100,000 units (~\$10 per pip on EUR/USD), 0.1 mini (~\$1/pip), 0.01 micro (~\$0.10/pip). Gold: 1 lot = 100 oz, so a \$1 move = \$100. Work through a real example with the live price."),
    Lesson("1.3", "Brokers, spread, commission and swap", "Bid/ask and the spread = broker's main cost to you. Commission on raw/ECN accounts (like Pepperstone Razor). Market maker vs STP/ECN. Swap = overnight interest when holding positions. Slippage in fast news. How to check your real trading cost per trade."),
    Lesson("1.4", "Leverage and margin - the double-edged sword", "Leverage 1:30 / 1:100 / 1:500 - you control a big position with a small deposit. Margin, free margin, margin level, margin call and stop-out. Show how 1:500 can wipe an account in one move. Why low effective leverage (use of maybe 1:5 to 1:10 of real exposure) keeps traders alive."),
    Lesson("1.5", "The honest truth about retail trading", "Regulated brokers must publish it: most retail CFD accounts (roughly 60-80%) lose money. Why: over-leverage, no stop-loss, revenge trading, no plan, too many trades, chasing 'signals'. What the minority who survive do differently: small risk, a tested plan, journal, patience. No system wins every trade; no one sees the future."),
    Lesson("1.6", "Market sessions and the best times to trade", "Sydney, Tokyo, London, New York sessions in Dubai time. London-New York overlap = most volume. Quiet Asian session ranges. Weekend gaps. Use market_timing to show real hourly volatility for EUR/USD and gold."),
    Lesson("2.1", "Candlesticks and timeframes", "What a candle shows (open, high, low, close). Bullish/bearish candles, wicks = rejection. Key patterns: pin bar, engulfing, doji, inside bar. Timeframes M5 to D1 and top-down analysis (higher TF decides direction)."),
    Lesson("2.2", "Trend, support and resistance", "Higher highs/higher lows = uptrend. Support/resistance zones (not exact lines), role reversal (old resistance becomes support), breakouts vs fake-outs. Use market_overview levels on the live chart as the example."),
    Lesson("2.3", "Indicators: moving averages, RSI, MACD, ATR", "EMA 20/50/200 for trend direction, RSI for momentum and overbought/oversold (and why 'overbought' is not a sell signal in a strong trend), MACD for momentum shifts, ATR for volatility and stop distance. Indicators lag price."),
    Lesson("2.4", "Chart patterns and price action setups", "Double top/bottom, head and shoulders, triangles, flags, channels. Pullback-to-support in a trend, breakout-and-retest. How to define entry, stop-loss and target for each."),
    Lesson("3.1", "Interest rates and central banks", "Fed, ECB, BoE, BoJ. Higher rates attract money -> stronger currency. Rate expectations matter more than the decision itself. Hawkish vs dovish. Why a Fed speech can move EUR/USD and gold."),
    Lesson("3.2", "Economic news: NFP, CPI, GDP, PMI", "What each report measures, forecast vs actual, why the 'surprise' moves price. Use economic_calendar for this week's real events and news_impact to show how past events moved EUR/USD and gold."),
    Lesson("3.3", "Gold, silver and commodities (wheat)", "Gold: safe haven, inverse to US dollar and real yields, central-bank buying. Silver: part precious, part industrial (solar, electronics), more volatile. Wheat: weather, harvests, Black Sea exports, USDA reports, seasonality. Contract sizes and why commodities can gap."),
    Lesson("3.4", "Risk-on / risk-off and market sentiment", "When fear rises money goes to USD, JPY, CHF, gold. Stocks and commodity currencies (AUD, NZD, CAD) fall. Reading headlines: use market_news to classify today's headlines as risk-on or risk-off."),
    Lesson("4.1", "Position sizing - the 1% rule", "Risk a fixed small % of the account per trade (0.5-2%). Lot size = risk amount / (stop distance x value per point). Practise with position_size_calculator on real numbers."),
    Lesson("4.2", "Stop-loss, take-profit and risk-reward", "Where to put a stop (beyond structure, using ATR), never moving it further away. Risk-reward 1:2 means you can be right only 40% of the time and still profit. Win rate x average win vs loss rate x average loss."),
    Lesson("4.3", "Drawdown and the maths of losing", "Losing 50% needs +100% to recover. Max daily/weekly loss limits. Why small consistent risk beats big bets. Correlation: EUR/USD long + gold long = both are 'short dollar', so risk doubles."),
    Lesson("4.4", "Trading psychology", "Fear, greed, FOMO, revenge trading, overtrading. Rules: fixed plan, stop after X losses, no trading during high-impact news without a plan, take breaks. Why automation (a bot) helps with discipline but not with a bad plan."),
    Lesson("5.1", "Writing a trading plan", "Markets, timeframes, sessions, exact entry rules, stop rules, targets, risk %, max trades per day, news rules. Help the student write his own one-page plan and save it to a file."),
    Lesson("5.2", "Backtesting and the trading journal", "Test the plan on past data (MT5 Strategy Tester or data tools) before real money. Needed sample: 50-100 trades. Journal every trade: reason, screenshot, result, emotion. Review weekly."),
    Lesson("5.3", "Demo -> small live -> scale up", "Trade the plan on demo for 1-3 months, then the smallest live size, and scale only after consistent results. Signs a strategy stopped working. How trading bots (EAs) fit in and what to check before trusting one."),
)

/** Contract size per 1.00 lot (USD-quoted symbols). */
val CONTRACT = linkedMapOf(
    "EURUSD" to 100000.0, "GBPUSD" to 100000.0, "AUDUSD" to 100000.0, "NZDUSD" to 100000.0,
    "XAUUSD" to 100.0, "XAGUSD" to 5000.0,
)

fun positionSize(balance: Double, riskPct: Double, entry: Double, stop: Double, symbol: String): String {
    val size = CONTRACT[symbol] ?: return "Unknown symbol"
    val dist = kotlin.math.abs(entry - stop)
    if (dist == 0.0) return "Entry and stop-loss cannot be the same."
    val riskAmt = balance * riskPct / 100.0
    val lossPerLot = dist * size
    val exact = riskAmt / lossPerLot
    var lots = kotlin.math.floor(exact * 100.0) / 100.0
    var warn = ""
    if (lots < 0.01) {
        lots = 0.01
        warn = "\n\u26A0 Even 0.01 lots risks $" + "%.2f".format(0.01 * lossPerLot) +
            " (" + "%.2f".format(0.01 * lossPerLot / balance * 100) + "% of account) - use a closer stop or skip."
    }
    val pips = if (size == 100000.0) " (" + "%.1f".format(dist / 0.0001) + " pips)" else ""
    return "Risk: $" + "%.2f".format(riskAmt) + " (" + riskPct + "% of $" + "%.2f".format(balance) + ")\n" +
        "Stop distance: " + "%.5f".format(dist).trimEnd('0').trimEnd('.') + pips + "\n" +
        "Loss per 1.00 lot: $" + "%.2f".format(lossPerLot) + "\n" +
        "Exact size: " + "%.3f".format(exact) + " lots\n" +
        "TRADE: " + "%.2f".format(lots) + " lots  ->  max loss $" + "%.2f".format(lots * lossPerLot) + warn
}
