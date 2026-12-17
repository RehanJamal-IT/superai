package com.rehan.superai

import java.time.Instant
import java.time.ZonedDateTime
import java.util.Locale
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min

/**
 * Same "Trade plan" brain as SuperAI on the laptop:
 *  WHEN  - the symbol's most active Dubai hours (from its own last 3 months), quiet hours, high-impact news to avoid,
 *          and a verdict for right now (GOOD / OK / WAIT / CLOSED)
 *  WHERE - Plan A (pullback) / Plan B (breakout) or range trades: order type, entry, stop-loss, TP1 / TP2,
 *          reward:risk and the lot size for your balance and risk %.
 * Rules-based probabilities - you decide and place the order yourself. SuperAI never trades.
 */
data class BestTimes(val profile: DoubleArray, val windows: List<Triple<Int, Int, Double>>, val quiet: List<Int>,
                     val avg: Double)

data class Setup(val side: String, val label: String, val order: String, val entry: Double, val zoneLow: Double,
                 val zoneHigh: Double, val sl: Double, var tp1: Double, var tp2: Double, val risk: Double,
                 var rr: Double, var lots: Double? = null, var lotsNote: String = "")

data class Plan(val sym: Sym, val price: Double, val verdict: String, val timeVerdict: String, val timeReason: String,
                val bt: BestTimes?, val setups: List<Setup>, val warnings: List<String>, val outlook: Market.Outlook,
                val events: List<Event>, val time: Long = System.currentTimeMillis())

data class PriceAlert(val id: Long, val key: String, val cond: String, val level: Double, val note: String,
                      val created: Long, val triggered: Long = 0, val priceThen: Double = 0.0)

object Pro {
    private val btCache = HashMap<String, Pair<Long, BestTimes>>()
    private val h1Cache = HashMap<String, Pair<Long, Bars>>()

    // ------------------------------------------------------------- helpers
    private fun ema(x: DoubleArray, n: Int): Double {
        if (x.isEmpty()) return Double.NaN
        val k = 2.0 / (n + 1)
        var e = x[0]
        for (i in 1 until x.size) e = x[i] * k + e * (1 - k)
        return e
    }

    private fun atr(b: Bars, n: Int = 14): Double {
        if (b.c.size < 2) return 0.0
        var v = b.h[0] - b.l[0]
        val a = 1.0 / n
        for (i in 1 until b.c.size) {
            val tr = maxOf(b.h[i] - b.l[i], abs(b.h[i] - b.c[i - 1]), abs(b.l[i] - b.c[i - 1]))
            v = v * (1 - a) + tr * a
        }
        return v
    }

    private fun h1(s: Sym): Bars {
        val c = h1Cache[s.key]
        if (c != null && System.currentTimeMillis() - c.first < 5 * 60_000) return c.second
        val b = Market.chart(s.ticker, "60m", "1mo")
        h1Cache[s.key] = System.currentTimeMillis() to b
        return b
    }

    // ------------------------------------------------------------- WHEN
    fun bestTimes(s: Sym): BestTimes {
        val c = btCache[s.key]
        if (c != null && System.currentTimeMillis() - c.first < 6 * 3600_000L) return c.second
        val b = Market.chart(s.ticker, "60m", "3mo")
        val sum = DoubleArray(24)
        val cnt = IntArray(24)
        for (i in b.c.indices) {
            val z = Instant.ofEpochMilli(b.t[i]).atZone(Market.DUBAI)
            if (z.dayOfWeek.value >= 6) continue
            if (b.c[i] <= 0) continue
            sum[z.hour] += (b.h[i] - b.l[i]) / b.c[i] * 100
            cnt[z.hour]++
        }
        val prof = DoubleArray(24) { if (cnt[it] > 0) sum[it] / cnt[it] else 0.0 }
        val active = prof.filter { it > 0 }.sorted()
        val thr = if (active.isEmpty()) 0.0 else active[(active.size * 0.65).toInt().coerceAtMost(active.size - 1)]
        val good = (0 until 24).filter { prof[it] > 0 && prof[it] >= thr }
        val win = ArrayList<Triple<Int, Int, Double>>()
        var start = -1
        var last = -2
        val vals = ArrayList<Double>()
        for (h in good) {
            if (h == last + 1 && start >= 0) { vals += prof[h] } else {
                if (start >= 0) win += Triple(start, (last + 1) % 24, vals.average())
                start = h; vals.clear(); vals += prof[h]
            }
            last = h
        }
        if (start >= 0) win += Triple(start, (last + 1) % 24, vals.average())
        val quiet = (0 until 24).filter { prof[it] > 0 }.sortedBy { prof[it] }.take(4)
        val bt = BestTimes(prof, win.sortedByDescending { it.third }, quiet, if (active.isEmpty()) 0.0 else active.average())
        btCache[s.key] = System.currentTimeMillis() to bt
        return bt
    }

    fun symbolEvents(s: Sym, events: List<Event>, hoursAhead: Int = 24): List<Event> {
        val now = System.currentTimeMillis()
        return events.filter { it.impact == "High" && it.country in s.ccy && it.time > now - 30 * 60_000 &&
            it.time < now + hoursAhead * 3600_000L }
    }

    fun timingVerdict(s: Sym, bt: BestTimes?, events: List<Event>): Pair<String, String> {
        val now = ZonedDateTime.now(Market.DUBAI)
        val dow = now.dayOfWeek.value
        if (dow == 6 || dow == 7 || (dow == 1 && now.hour < 2)) return "CLOSED" to "weekend - market closed (opens Monday ~02:00 Dubai)"
        val t = System.currentTimeMillis()
        for (e in symbolEvents(s, events, 2)) {
            val mins = (e.time - t) / 60_000
            if (mins in -20..90) {
                val w = if (mins > 0) "in $mins min" else "${-mins} min ago"
                return "WAIT" to "high-impact news ${e.country} ${e.title} $w - wait until ~30 min after it (${Market.dubai(e.time + 1_800_000)})"
            }
        }
        if (bt == null) return "OK" to "timing data not loaded"
        val h = now.hour
        if (h in bt.quiet) return "WAIT" to "quiet hour for this symbol - small moves, wider spreads"
        val inWin = bt.windows.any { (a, b, _) -> if (a < b) h in a until b else (h >= a || h < b) }
        return if (inWin) "GOOD" to "one of the most active hours for this symbol" else "OK" to "normal activity - better inside the best hours"
    }

    // ------------------------------------------------------------- WHERE
    private fun setup(side: String, price: Double, entry: Double, slRef: Double, atr: Double, label: String): Setup {
        val sl: Double
        val risk: Double
        val tp1: Double
        val tp2: Double
        if (side == "BUY") {
            sl = max(min(slRef, entry - 0.8 * atr), entry - 2.0 * atr)
            risk = entry - sl
            tp1 = entry + 1.5 * risk; tp2 = entry + 2.5 * risk
        } else {
            sl = min(max(slRef, entry + 0.8 * atr), entry + 2.0 * atr)
            risk = sl - entry
            tp1 = entry - 1.5 * risk; tp2 = entry - 2.5 * risk
        }
        val order = when {
            abs(entry - price) < 0.2 * atr -> "$side NOW (market)"
            (side == "BUY") == (entry < price) -> "$side LIMIT"
            else -> "$side STOP"
        }
        return Setup(side, label, order, entry, entry - 0.15 * atr, entry + 0.15 * atr, sl, tp1, tp2, risk, 1.5)
    }

    /** Money per 1.0 price move per 1 lot (standard contract sizes; your broker may differ - check in MT5). */
    private fun contract(key: String): Double? = when (key) {
        "EURUSD", "GBPUSD", "AUDUSD" -> 100_000.0
        "GOLD" -> 100.0
        "SILVER" -> 5_000.0
        else -> null
    }

    fun lotSize(key: String, entry: Double, sl: Double, balance: Double, riskPct: Double): Pair<Double?, String> {
        if (balance <= 0) return null to "enter your balance in Settings to get the lot size"
        val per = contract(key) ?: return null to "lot size not known for this symbol - check in MT5"
        val money = balance * riskPct / 100
        val lots = floor(money / (abs(entry - sl) * per) / 0.01 + 1e-9) * 0.01
        if (lots < 0.01) return 0.01 to "even 0.01 lot risks more than $riskPct% - skip this trade"
        return lots to "loses ${"%.0f".format(money)} ($riskPct% of ${"%.0f".format(balance)}) if the stop-loss is hit"
    }

    fun plan(s: Sym, price: Double, a: Analysis, o: Market.Outlook, events: List<Event>,
             balance: Double, riskPct: Double, spread: Double = 0.0): Plan {
        val b = h1(s)
        val atr = atr(b).takeIf { it > 0 } ?: (a.atr / 4)
        val ema20 = ema(b.c, 20)
        val res = a.resistance
        val sup = a.support
        val bt = try { bestTimes(s) } catch (_: Exception) { null }
        val (tv, tr) = timingVerdict(s, bt, events)
        val setups = ArrayList<Setup>()
        when (o.direction) {
            "UP" -> {
                val c = listOfNotNull(ema20.takeIf { !it.isNaN() }, sup).filter { it in (price - 1.5 * atr)..price && it < price }
                val pull = c.maxOrNull() ?: (price - 0.5 * atr)
                setups += setup("BUY", price, pull, (if (sup != null && sup < pull) sup else pull) - 0.5 * atr, atr,
                    "Plan A - buy the pullback (safer, better price)")
                if (res != null && res - price < 2 * atr)
                    setups += setup("BUY", price, res + 0.2 * atr, res - 0.8 * atr, atr,
                        "Plan B - buy the breakout (only after a candle CLOSES above resistance)")
            }
            "DOWN" -> {
                val c = listOfNotNull(ema20.takeIf { !it.isNaN() }, res).filter { it in price..(price + 1.5 * atr) && it > price }
                val pull = c.minOrNull() ?: (price + 0.5 * atr)
                setups += setup("SELL", price, pull, (if (res != null && res > pull) res else pull) + 0.5 * atr, atr,
                    "Plan A - sell the pullback (safer, better price)")
                if (sup != null && price - sup < 2 * atr)
                    setups += setup("SELL", price, sup - 0.2 * atr, sup + 0.8 * atr, atr,
                        "Plan B - sell the breakdown (only after a candle CLOSES below support)")
            }
            else -> if (res != null && sup != null && res - sup > 2.5 * atr) {
                setups += setup("SELL", price, res - 0.1 * atr, res + 0.5 * atr, atr, "Range - sell near the top")
                setups += setup("BUY", price, sup + 0.1 * atr, sup - 0.5 * atr, atr, "Range - buy near the bottom")
                for (x in setups) {
                    x.tp1 = (res + sup) / 2
                    x.tp2 = if (x.side == "SELL") sup + 0.3 * atr else res - 0.3 * atr
                    x.rr = if (x.risk > 0) (abs(x.tp1 - x.entry) / x.risk * 10).toInt() / 10.0 else 0.0
                }
            }
        }
        val warnings = ArrayList<String>()
        if (o.confidence < 55) warnings += "low confidence (${o.confidence}%) - signals disagree; smaller size or skip"
        if (o.direction == "UP" && a.rsi > 72) warnings += "RSI ${"%.0f".format(a.rsi)} overbought - do NOT chase, wait for the pullback (Plan A)"
        if (o.direction == "DOWN" && a.rsi < 28) warnings += "RSI ${"%.0f".format(a.rsi)} oversold - do NOT chase, wait for the pullback (Plan A)"
        if (spread > 0.15 * atr) warnings += "spread is wide right now - wait"
        val verdict = when {
            setups.isEmpty() -> { warnings += "no clear direction and the range is too small - best trade now is no trade"; "NO TRADE" }
            tv == "WAIT" || tv == "CLOSED" -> "WAIT"
            warnings.isNotEmpty() -> "CAREFUL"
            else -> "READY"
        }
        for (x in setups) {
            val (l, n) = lotSize(s.key, x.entry, x.sl, balance, riskPct)
            x.lots = l; x.lotsNote = n
        }
        return Plan(s, price, verdict, tv, tr, bt, setups, warnings, o, symbolEvents(s, events))
    }

    fun icon(v: String) = when (v) { "READY" -> "🟢"; "CAREFUL" -> "🟡"; "WAIT" -> "⏳"; else -> "⛔" }

    fun text(p: Plan, full: Boolean = true): String {
        val d = p.sym.digits
        val f = { x: Double -> Market.fmt(x, d) }
        val sb = StringBuilder("${icon(p.verdict)} ${p.sym.name} ${f(p.price)} - ${p.verdict}  (outlook ${p.outlook.direction} ${p.outlook.confidence}%)\n")
        sb.append("⏰ Now: ${p.timeVerdict} - ${p.timeReason}\n")
        if (full && p.bt != null) {
            sb.append("Best hours (Dubai, Mon-Fri): " + p.bt.windows.take(3).joinToString(", ") {
                "%02d:00-%02d:00".format(Locale.ROOT, it.first, it.second) } + "\n")
            sb.append("Quiet: " + p.bt.quiet.sorted().joinToString(", ") { "%02d:00".format(Locale.ROOT, it) } + "\n")
        }
        if (p.events.isNotEmpty()) sb.append("⚠ Avoid ±30 min: " + p.events.take(3).joinToString("; ") {
            "${Market.dubai(it.time)} ${it.country} ${it.title}" } + "\n")
        for (x in p.setups) {
            sb.append("▶ ${x.label}\n   ${x.order} at ${f(x.entry)} (zone ${f(x.zoneLow)}-${f(x.zoneHigh)})\n")
            sb.append("   Stop-loss ${f(x.sl)} | TP1 ${f(x.tp1)} (close half, stop to entry) | TP2 ${f(x.tp2)} | R:R ${x.rr}\n")
            sb.append("   Lot: ${x.lots?.let { "%.2f".format(Locale.ROOT, it) } ?: "-"} (${x.lotsNote})\n")
        }
        p.warnings.forEach { sb.append("⚠ $it\n") }
        return sb.toString().trim()
    }

    // ------------------------------------------------------------- alerts
    fun crossed(a: PriceAlert, price: Double) = a.triggered == 0L &&
        ((a.cond == "above" && price >= a.level) || (a.cond == "below" && price <= a.level))
}
