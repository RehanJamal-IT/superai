package com.rehan.superai

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.view.View
import android.widget.RemoteViews
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.time.DayOfWeek
import java.time.Instant
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.math.abs

/**
 * BIG home-screen widget for EUR/USD (+ a Gold line):
 *  - price updated every second (while the screen is on) by LiveService
 *  - which forex sessions (Sydney / Tokyo / London / New York) are open
 *  - 5m / 15m / 30m / 1h / 1d arrows, news good/bad count, hint
 *  - TRADE IDEA: buy or sell, entry, stop-loss, TP1/TP2, close-by time (rules-based, same engine as the app's plan)
 *  - JUST OUT (news already released + what EUR/USD did after it), IMPACTING NOW, COMING NEXT
 *  - when a NEW relevant headline appears, everything is recalculated and you get a notification
 * It is NOT a prediction and NOT advice. SuperAI never trades.
 */
class MarketWidget : AppWidgetProvider() {
    override fun onUpdate(ctx: Context, mgr: AppWidgetManager, ids: IntArray) {
        WidgetUi.render(ctx)
        WidgetWork.schedule(ctx)
        WidgetWork.now(ctx)
    }

    override fun onEnabled(ctx: Context) {
        WidgetWork.schedule(ctx)
        WidgetWork.now(ctx)
    }

    override fun onDisabled(ctx: Context) {
        WorkManager.getInstance(ctx).cancelUniqueWork("superai_widget")
    }

    override fun onReceive(ctx: Context, intent: Intent) {
        super.onReceive(ctx, intent)
        if (intent.action == ACTION_REFRESH) WidgetWork.now(ctx)
    }

    companion object {
        const val ACTION_REFRESH = "com.rehan.superai.WIDGET_REFRESH"
    }
}

object WidgetWork {
    private fun net() = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

    fun schedule(ctx: Context) {
        val req = PeriodicWorkRequestBuilder<WidgetWorker>(15, TimeUnit.MINUTES).setConstraints(net()).build()
        WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("superai_widget", ExistingPeriodicWorkPolicy.UPDATE, req)
    }

    fun now(ctx: Context) {
        val req = OneTimeWorkRequestBuilder<WidgetWorker>().setConstraints(net()).build()
        WorkManager.getInstance(ctx).enqueueUniqueWork("superai_widget_now", ExistingWorkPolicy.REPLACE, req)
    }
}

class WidgetWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        return try {
            withContext(Dispatchers.IO) { WidgetData.refresh(applicationContext) }
            Result.success()
        } catch (e: Exception) {
            WidgetUi.setError(applicationContext, e.message ?: "no connection")
            Result.retry()
        }
    }
}

/** Foreground service: price every second while the screen is on, full re-read every ~90 s and on new news. */
class LiveService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var job: Job? = null
    @Volatile private var deepRunning = false
    @Volatile private var forceDeep = true

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            prefs(this).edit().putBoolean("live", false).apply()
            job?.cancel(); job = null
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return START_NOT_STICKY
        }
        prefs(this).edit().putBoolean("live", true).apply()
        startFg()
        forceDeep = true
        if (job == null) job = scope.launch { loop() }
        return START_STICKY
    }

    override fun onDestroy() {
        job?.cancel()
        super.onDestroy()
    }

    private fun startFg() {
        val nm = getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CH) == null)
            nm.createNotificationChannel(NotificationChannel(CH, "Live market widget", NotificationManager.IMPORTANCE_LOW))
        val stop = PendingIntent.getService(this, 21, Intent(this, LiveService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = Notification.Builder(this, CH)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("SuperAI live market widget is on")
            .setContentText("Price updates every second while the screen is on. Tap Stop to save battery.")
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, "Stop", stop).build())
            .build()
        if (Build.VERSION.SDK_INT >= 34) startForeground(NOTE_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        else startForeground(NOTE_ID, n)
    }

    private suspend fun loop() {
        val pm = getSystemService(PowerManager::class.java)
        var tick = 0
        var lastDeep = 0L
        while (scope.isActive) {
            val t0 = System.currentTimeMillis()
            if (pm.isInteractive) {
                if (!deepRunning && (forceDeep || t0 - lastDeep > 90_000L)) {
                    forceDeep = false
                    lastDeep = t0
                    deepRunning = true
                    scope.launch {
                        try { WidgetData.refresh(applicationContext) } catch (e: Exception) { WidgetUi.setError(applicationContext, e.message ?: "offline") }
                        deepRunning = false
                    }
                }
                try { WidgetData.tick(applicationContext, tick % 5 == 0) } catch (_: Exception) { }
                tick++
            }
            delay(maxOf(250L, 1000L - (System.currentTimeMillis() - t0)))
        }
    }

    companion object {
        const val ACTION_STOP = "com.rehan.superai.LIVE_STOP"
        private const val CH = "superai_live"
        private const val NOTE_ID = 7001

        fun prefs(ctx: Context) = ctx.getSharedPreferences("superai_widget", Context.MODE_PRIVATE)

        fun start(ctx: Context) {
            ctx.startForegroundService(Intent(ctx, LiveService::class.java))
        }

        /** Called when the app opens: start the live price unless you pressed Stop. */
        fun startIfWanted(ctx: Context) {
            if (prefs(ctx).getBoolean("live", true)) start(ctx)
        }
    }
}

/** Collects the numbers (network) and stores the last result so the widget can always draw something. */
object WidgetData {
    private val TFS = listOf(Triple("5m", "5m", "2d"), Triple("15m", "15m", "5d"), Triple("30m", "30m", "5d"),
        Triple("1h", "60m", "1mo"), Triple("1d", "1d", "1y"))
    private val FEEDS = setOf("FXStreet", "investingLive", "Investing.com", "Bloomberg", "CNBC", "Forex Factory",
        "Federal Reserve", "ECB", "Google: EURUSD", "Google: Gold", "Google: Fed ECB CPI", "Google: Oil Dollar")
    private const val PREFS = "superai_widget"
    private val HHMM = DateTimeFormatter.ofPattern("HH:mm", Locale.ENGLISH)

    private fun hhmm(ms: Long) = HHMM.format(Instant.ofEpochMilli(ms).atZone(Market.DUBAI))
    private fun line(c: Int, s: String) = JSONObject().put("c", c).put("s", s)

    /** Drops headlines that are really about another market (silver, oil, stocks...) so the news list stays on topic. */
    private fun relevant(s: Sym?, title: String): Boolean {
        val t = title.lowercase(Locale.ROOT)
        val (strong, other) = when (s?.key) {
            "EURUSD" -> listOf("euro", "eur/", "eurusd", "ecb", "lagarde") to
                listOf("silver", "xag", "gold", "xau", "crude", "oil", "aramco", "wheat", "bitcoin", "crypto", "copper", "nasdaq", "stocks")
            "GOLD" -> listOf("gold", "xau", "bullion") to
                listOf("silver", "xag", "crude", "oil", "aramco", "wheat", "bitcoin", "crypto", "copper")
            else -> return true
        }
        return !(other.any { t.contains(it) } && strong.none { t.contains(it) })
    }

    private fun sym(k: String) = Market.SYMBOLS.first { it.key == k }

    /** Full re-read: prices, 5 timeframes, news, calendar, outlook, trade idea. Also called on every new headline. */
    fun refresh(ctx: Context) {
        Market.initCache(ctx)
        val now = System.currentTimeMillis()
        val sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val store = Store(ctx)
        val eur = sym("EURUSD")
        val gold = sym("GOLD")
        val heads = try { Market.news(Market.DEFAULT_FEEDS.filter { it.first in FEEDS }, mutableMapOf()) } catch (_: Exception) { emptyList() }
        val events = try { Market.calendar() } catch (_: Exception) { emptyList() }
        val root = JSONObject()
        root.put("time", now)

        // ---------- EUR/USD numbers
        val q = Market.quote(eur)
        val prevE = q.price / (1 + q.changePct / 100.0)
        val e = JSONObject()
        e.put("price", q.price); e.put("prev", prevE); e.put("digits", eur.digits)
        val tf = JSONArray()
        for ((_, iv, rg) in TFS) tf.put(try { Market.tfScore(eur.ticker, iv, rg) } catch (_: Exception) { 0 })
        e.put("tf", tf)
        val eh = Market.headlinesFor(heads, eur).filter { relevant(eur, it.title) }
        var good = 0
        var bad = 0
        for (h in eh.filter { now - it.time < 6 * 3600_000L }) {
            val sc = Market.headlineScore(eur, h.title)
            if (sc > 0) good++ else if (sc < 0) bad++
        }
        e.put("good", good); e.put("bad", bad)

        // ---------- prices of the last 2 days (to see what price did after each news)
        val bars = try { Market.chart(eur.ticker, "5m", "2d") } catch (_: Exception) { null }
        fun closeAt(ms: Long): Double? {
            if (bars == null || bars.t.isEmpty()) return null
            var r: Double? = null
            for (i in bars.t.indices) { if (bars.t[i] <= ms) r = bars.c[i] else break }
            return r
        }
        val lastBar = bars?.t?.lastOrNull() ?: 0L
        fun reaction(ms: Long): Pair<Double, String>? {
            val c0 = closeAt(ms) ?: return null
            for ((mins, lab) in listOf(60 to "1h", 15 to "15m", 5 to "5m")) {
                val t1 = ms + mins * 60_000L
                if (t1 <= lastBar) {
                    val c1 = closeAt(t1) ?: continue
                    return ((c1 - c0) / c0 * 100.0) to lab
                }
            }
            return null
        }
        fun react(ms: Long): String {
            val r = reaction(ms) ?: return " -> too fresh to judge"
            val arrow = if (r.first > 0.01) "▲" else if (r.first < -0.01) "▼" else "•"
            return String.format(Locale.ROOT, " -> EUR/USD %s%+.2f%% in %s", arrow, r.first, r.second)
        }
        fun rc(ms: Long): Int { val r = reaction(ms)?.first ?: return 0; return if (r > 0.01) 1 else if (r < -0.01) -1 else 0 }

        // ---------- JUST OUT: events already released (EUR/USD currencies) + older market-moving headlines
        val outL = JSONArray()
        val pastEv = events.filter { it.impact in setOf("High", "Medium") && it.country in eur.ccy &&
            it.time < now - 5 * 60_000L && now - it.time < 12 * 3600_000L }.sortedByDescending { it.time }.take(3)
        for (ev in pastEv) {
            val fc = if (ev.forecast.isBlank()) "" else " (forecast ${ev.forecast})"
            outL.put(line(rc(ev.time), "${hhmm(ev.time)} ${ev.country} ${ev.title}$fc" + react(ev.time)))
        }
        val older = eh.filter { now - it.time in (90 * 60_000L)..(12 * 3600_000L) && Market.headlineScore(eur, it.title) != 0 }.take(2)
        for (h in older) outL.put(line(rc(h.time), "${hhmm(h.time)} [${h.source}] ${h.title.take(70)}" + react(h.time)))
        if (outL.length() == 0) outL.put(line(0, "nothing market-moving in the last 12 hours"))
        e.put("out", outL)

        // ---------- IMPACTING NOW: fresh headlines (90 min) + any event inside its +-30 min window
        val nowL = JSONArray()
        for (ev in events.filter { it.impact == "High" && it.country in eur.ccy && abs(it.time - now) < 30 * 60_000L })
            nowL.put(line(2, "⚡ ${ev.country} ${ev.title} (${hhmm(ev.time)}) - avoid new trades +-30 min"))
        val fresh = eh.filter { now - it.time < 90 * 60_000L }
        for (h in fresh.take(3)) {
            val sc = Market.headlineScore(eur, h.title)
            val tag = if (sc > 0) "▲ good for EUR/USD" else if (sc < 0) "▼ bad for EUR/USD" else "• neutral"
            nowL.put(line(sc, "${hhmm(h.time)} [${h.source}] ${h.title.take(70)}  $tag"))
        }
        if (nowL.length() == 0) nowL.put(line(0, "no fresh EUR/USD news in the last 90 minutes"))
        e.put("now", nowL)

        // ---------- COMING NEXT
        val nextL = JSONArray()
        for (ev in events.filter { it.impact == "High" && it.country in eur.ccy && it.time > now + 25 * 60_000L &&
            it.time < now + 24 * 3600_000L }.take(3)) {
            val mins = ((ev.time - now) / 60_000L).toInt()
            val inTxt = if (mins >= 60) "${mins / 60}h${"%02d".format(mins % 60)}m" else "${mins}m"
            val imp = try { Briefing.impactText(ev, false).replace("\n", " ").take(60) } catch (_: Exception) { "" }
            nextL.put(line(2, "in $inTxt (${hhmm(ev.time)}) ${ev.country} ${ev.title}" + if (imp.isNotBlank()) " - $imp" else ""))
        }
        if (nextL.length() == 0) nextL.put(line(0, "no high-impact EUR/USD event in the next 24 hours"))
        e.put("next", nextL)

        // ---------- outlook + trade idea (same engine as the app)
        var adviceShort = ""
        try {
            val a = Market.analyse(eur, q.price)
            val o = Market.outlook(eur, q.price, a, heads)
            val bal = store.balance.takeIf { it > 0 } ?: 100.0
            val p = Pro.plan(eur, q.price, a, o, events, bal, store.riskPct.takeIf { it > 0 } ?: 1.0)
            val ad = JSONObject()
            ad.put("verdict", p.verdict); ad.put("dir", o.direction); ad.put("conf", o.confidence)
            ad.put("timeReason", p.timeReason)
            val setups = JSONArray()
            for (x in p.setups.take(2)) {
                setups.put(JSONObject().put("side", x.side).put("label", x.label).put("order", x.order).put("entry", x.entry)
                    .put("sl", x.sl).put("tp1", x.tp1).put("tp2", x.tp2).put("rr", x.rr)
                    .put("lots", x.lots ?: 0.0).put("note", x.lotsNote))
            }
            ad.put("setups", setups)
            val w = JSONArray(); p.warnings.take(2).forEach { w.put(it) }
            ad.put("warnings", w)
            e.put("advice", ad)
            val x0 = p.setups.firstOrNull()
            adviceShort = if (x0 != null) "${p.verdict}: ${x0.side} ${Market.fmt(x0.entry, eur.digits)}, SL ${Market.fmt(x0.sl, eur.digits)}, TP1 ${Market.fmt(x0.tp1, eur.digits)}"
                else "${p.verdict}: no trade now"
        } catch (_: Exception) { }
        root.put("e", e)

        // ---------- Gold (compact line)
        try {
            val g = JSONObject()
            val gq = Market.quote(gold)
            g.put("price", gq.price); g.put("prev", gq.price / (1 + gq.changePct / 100.0)); g.put("digits", gold.digits)
            val gt = JSONArray()
            for ((_, iv, rg) in TFS) gt.put(try { Market.tfScore(gold.ticker, iv, rg) } catch (_: Exception) { 0 })
            g.put("tf", gt)
            var gg = 0
            var gb = 0
            for (h in Market.headlinesFor(heads, gold).filter { relevant(gold, it.title) && now - it.time < 6 * 3600_000L }) {
                val sc = Market.headlineScore(gold, h.title)
                if (sc > 0) gg++ else if (sc < 0) gb++
            }
            g.put("good", gg); g.put("bad", gb)
            root.put("g", g)
        } catch (_: Exception) { }

        // ---------- NEW relevant headline -> re-read done above; tell the phone
        try {
            val seen = JSONArray(sp.getString("seen", "[]"))
            val seenSet = HashSet<String>()
            for (i in 0 until seen.length()) seenSet.add(seen.getString(i))
            val firstRun = seenSet.isEmpty()
            val newOnes = eh.filter { now - it.time < 30 * 60_000L && it.title.hashCode().toString() !in seenSet }
            for (h in eh) seenSet.add(h.title.hashCode().toString())
            val keep = JSONArray(); seenSet.toList().takeLast(300).forEach { keep.put(it) }
            sp.edit().putString("seen", keep.toString()).apply()
            if (!firstRun && newOnes.isNotEmpty()) {
                val h = newOnes.first()
                root.put("newNews", h.title.take(90)); root.put("newNewsTime", now)
                Notify.show(ctx, "📰 New EUR/USD news - idea updated", "${h.title.take(110)}\n$adviceShort", 7002)
            } else {
                root.put("newNews", sp.getString("newNews", "") ?: "")
                root.put("newNewsTime", sp.getLong("newNewsTime", 0L))
            }
            sp.edit().putString("newNews", root.optString("newNews")).putLong("newNewsTime", root.optLong("newNewsTime")).apply()
        } catch (_: Exception) { }

        sp.edit().putString("cache", root.toString()).putString("err", "").apply()
        WidgetUi.render(ctx)
    }

    /** Every second: live EUR/USD price (Gold every 5 s) -> only the price text of the widget is redrawn. */
    fun tick(ctx: Context, withGold: Boolean) {
        val sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val pe = Market.livePrice(sym("EURUSD"))
        sp.edit().putFloat("live_e", pe.toFloat()).putLong("live_e_t", System.currentTimeMillis()).apply()
        if (withGold) try {
            val pg = Market.livePrice(sym("GOLD"))
            sp.edit().putFloat("live_g", pg.toFloat()).putLong("live_g_t", System.currentTimeMillis()).apply()
        } catch (_: Exception) { }
        WidgetUi.tickPartial(ctx)
    }

    fun cached(ctx: Context): JSONObject? {
        val s = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("cache", null) ?: return null
        return try { JSONObject(s) } catch (_: Exception) { null }
    }

    fun error(ctx: Context): String = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("err", "") ?: ""
    fun setError(ctx: Context, e: String) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("err", e).apply()
    }
}

/** Draws the widget from the stored numbers. */
object WidgetUi {
    private val GREEN = Color.parseColor("#2FCF7A")
    private val RED = Color.parseColor("#FF5C6C")
    private val GREY = Color.parseColor("#9AA0AA")
    private val ORANGE = Color.parseColor("#FFB02E")
    private val WHITE = Color.parseColor("#D4D7DD")
    private val LABELS = listOf("5m", "15m", "30m", "1h", "1d")
    private val TF = intArrayOf(R.id.s0_tf0, R.id.s0_tf1, R.id.s0_tf2, R.id.s0_tf3, R.id.s0_tf4)

    fun setError(ctx: Context, msg: String) {
        WidgetData.setError(ctx, msg)
        render(ctx)
    }

    private fun col(c: Int) = when (c) { 1 -> GREEN; -1 -> RED; 2 -> ORANGE; else -> WHITE }

    private fun lines(arr: JSONArray?): CharSequence {
        val sb = SpannableStringBuilder()
        if (arr == null) return sb
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val start = sb.length
            sb.append(o.getString("s"))
            sb.setSpan(ForegroundColorSpan(col(o.getInt("c"))), start, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            if (i < arr.length() - 1) sb.append("\n")
        }
        return sb
    }

    /** Which forex sessions are open now (shown in Dubai time). */
    private fun sessions(): String {
        val nowUtc = ZonedDateTime.now(ZoneId.of("UTC"))
        val ny = nowUtc.withZoneSameInstant(ZoneId.of("America/New_York"))
        val closed = (ny.dayOfWeek == DayOfWeek.SATURDAY) || (ny.dayOfWeek == DayOfWeek.FRIDAY && ny.hour >= 17) ||
            (ny.dayOfWeek == DayOfWeek.SUNDAY && ny.hour < 17)
        if (closed) return "Forex market CLOSED (weekend) - reopens Sunday 17:00 New York time"
        val list = listOf(Triple("Sydney", "Australia/Sydney", 8 to 17), Triple("Tokyo", "Asia/Tokyo", 9 to 18),
            Triple("London", "Europe/London", 8 to 17), Triple("New York", "America/New_York", 8 to 17))
        val open = ArrayList<String>()
        val shut = ArrayList<String>()
        for ((name, zone, hrs) in list) {
            val z = nowUtc.withZoneSameInstant(ZoneId.of(zone))
            val weekday = z.dayOfWeek != DayOfWeek.SATURDAY && z.dayOfWeek != DayOfWeek.SUNDAY
            val isOpen = weekday && z.hour >= hrs.first && z.hour < hrs.second
            if (isOpen) {
                val end = z.withHour(hrs.second).withMinute(0).withSecond(0).withZoneSameInstant(Market.DUBAI)
                open += "$name (till ${end.format(DateTimeFormatter.ofPattern("HH:mm"))})"
            } else shut += name
        }
        val both = open.any { it.startsWith("London") } && open.any { it.startsWith("New York") }
        return (if (open.isEmpty()) "No major session open - quiet" else "OPEN: " + open.joinToString(", ")) +
            (if (shut.isNotEmpty()) "  |  closed: " + shut.joinToString(", ") else "") +
            (if (both) "  |  London+NY overlap = most volatile" else "")
    }

    private fun priceTexts(ctx: Context, v: RemoteViews, c: JSONObject?) {
        val sp = ctx.getSharedPreferences("superai_widget", Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        val e = c?.optJSONObject("e")
        if (e != null) {
            var p = e.getDouble("price")
            if (now - sp.getLong("live_e_t", 0L) < 30_000L) p = sp.getFloat("live_e", p.toFloat()).toDouble()
            val chg = (p / e.getDouble("prev") - 1) * 100
            val up = chg >= 0
            v.setTextViewText(R.id.s0_price, Market.fmt(p, e.getInt("digits")))
            v.setTextColor(R.id.s0_price, if (up) GREEN else RED)
            v.setTextViewText(R.id.s0_chg, (if (up) "▲" else "▼") + String.format(Locale.ROOT, "%+.2f%%", chg))
            v.setTextColor(R.id.s0_chg, if (up) GREEN else RED)
        }
        val g = c?.optJSONObject("g")
        if (g != null) {
            var p = g.getDouble("price")
            if (now - sp.getLong("live_g_t", 0L) < 30_000L) p = sp.getFloat("live_g", p.toFloat()).toDouble()
            val chg = (p / g.getDouble("prev") - 1) * 100
            v.setTextViewText(R.id.s1_price, Market.fmt(p, g.getInt("digits")) + "  " + (if (chg >= 0) "▲" else "▼") +
                String.format(Locale.ROOT, "%+.2f%%", chg))
            v.setTextColor(R.id.s1_price, if (chg >= 0) GREEN else RED)
        }
    }

    /** Called every second by LiveService: updates only the price numbers (cheap). */
    fun tickPartial(ctx: Context) {
        val c = WidgetData.cached(ctx) ?: return
        val mgr = AppWidgetManager.getInstance(ctx)
        val ids = mgr.getAppWidgetIds(ComponentName(ctx, MarketWidget::class.java))
        if (ids.isEmpty()) return
        val v = RemoteViews(ctx.packageName, R.layout.widget_market)
        priceTexts(ctx, v, c)
        mgr.partiallyUpdateAppWidget(ids, v)
    }

    private fun tfLine(tf: JSONArray): CharSequence {
        val sb = SpannableStringBuilder()
        for (k in 0 until 5) {
            val sc = tf.optInt(k, 0)
            val s = LABELS[k] + (if (sc > 0) "▲" else if (sc < 0) "▼" else "•")
            val st = sb.length
            sb.append(s)
            sb.setSpan(ForegroundColorSpan(if (sc > 0) GREEN else if (sc < 0) RED else GREY), st, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            if (k < 4) sb.append(" ")
        }
        return sb
    }

    private fun adviceText(e: JSONObject, digits: Int): CharSequence {
        val sb = SpannableStringBuilder()
        fun add(s: String, c: Int, last: Boolean = false) {
            val st = sb.length
            sb.append(s)
            sb.setSpan(ForegroundColorSpan(c), st, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            if (!last) sb.append("\n")
        }
        val ad = e.optJSONObject("advice") ?: return "no idea yet - waiting for data"
        val verdict = ad.getString("verdict")
        val f = { x: Double -> Market.fmt(x, digits) }
        val vc = when (verdict) { "READY" -> GREEN; "CAREFUL" -> ORANGE; else -> GREY }
        add("$verdict  - trend/news signal strength ${ad.getInt("conf")}% (${ad.getString("dir")}), not a win chance", vc)
        val setups = ad.getJSONArray("setups")
        if (setups.length() == 0) add("No trade now - best trade is no trade.", GREY)
        for (i in 0 until setups.length()) {
            val x = setups.getJSONObject(i)
            val side = x.getString("side")
            val sc = if (side == "BUY") GREEN else RED
            add("${if (side == "BUY") "▲ BUY" else "▼ SELL"}  ${x.getString("label")}", sc)
            add("  ${x.getString("order")} at ${f(x.getDouble("entry"))}", WHITE)
            add("  Stop-loss ${f(x.getDouble("sl"))}   TP1 ${f(x.getDouble("tp1"))}   TP2 ${f(x.getDouble("tp2"))}   R:R ${x.getDouble("rr")}", WHITE)
            val lots = x.getDouble("lots")
            add("  Lot ${"%.2f".format(Locale.ROOT, lots)} - ${x.getString("note")}", GREY)
        }
        val closeBy = java.time.ZonedDateTime.now(Market.DUBAI).plusHours(1).format(DateTimeFormatter.ofPattern("HH:mm"))
        if (setups.length() > 0) add("Close by $closeBy (1 hour) if neither TP nor stop is hit.", ORANGE)
        val w = ad.optJSONArray("warnings")
        if (w != null) for (i in 0 until w.length()) add("⚠ ${w.getString(i)}", ORANGE, i == w.length() - 1)
        return sb
    }

    fun render(ctx: Context) {
        val v = RemoteViews(ctx.packageName, R.layout.widget_market)
        val open = PendingIntent.getActivity(ctx, 11, Intent(ctx, MainActivity::class.java).apply { putExtra("tab", 1) },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        v.setOnClickPendingIntent(R.id.w_root, open)
        // refresh button: starts/refreshes the live service (a tap on a widget may start a foreground service)
        val refresh = PendingIntent.getForegroundService(ctx, 12, Intent(ctx, LiveService::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        v.setOnClickPendingIntent(R.id.w_refresh, refresh)
        v.setTextViewText(R.id.w_sessions, sessions())

        val c = WidgetData.cached(ctx)
        val err = WidgetData.error(ctx)
        if (c == null) {
            v.setTextViewText(R.id.w_time, if (err.isNotEmpty()) "offline - tap ⟳" else "loading...")
        } else {
            val ageMin = ((System.currentTimeMillis() - c.getLong("time")) / 60_000L).toInt()
            val t = Instant.ofEpochMilli(c.getLong("time")).atZone(Market.DUBAI).format(DateTimeFormatter.ofPattern("HH:mm:ss"))
            v.setTextViewText(R.id.w_time, if (err.isNotEmpty()) "offline - last read $t" else "re-read $t" + if (ageMin > 40) " (old)" else "")
            priceTexts(ctx, v, c)
            val e = c.optJSONObject("e")
            if (e != null) {
                val tf = e.getJSONArray("tf")
                var ups = 0
                var downs = 0
                for (k in 0 until 5) {
                    val sc = tf.optInt(k, 0)
                    if (sc > 0) ups++ else if (sc < 0) downs++
                    v.setTextViewText(TF[k], LABELS[k] + (if (sc > 0) " ▲" else if (sc < 0) " ▼" else " •"))
                    v.setTextColor(TF[k], if (sc > 0) GREEN else if (sc < 0) RED else GREY)
                }
                val good = e.optInt("good", 0)
                val bad = e.optInt("bad", 0)
                v.setTextViewText(R.id.s0_good, "▲ $good good")
                v.setTextViewText(R.id.s0_bad, "▼ $bad bad")
                val net = ups - downs
                val dir = if (net >= 3) 1 else if (net <= -3) -1 else 0
                val newsDir = if (good - bad >= 1) 1 else if (good - bad <= -1) -1 else 0
                val hint: String
                val hc: Int
                if (dir == 0) { hint = "MIXED - wait"; hc = GREY }
                else if (newsDir == -dir) { hint = "WAIT - news disagrees"; hc = ORANGE }
                else { hint = (if (dir > 0) "LEAN UP" else "LEAN DOWN") + (if (newsDir == dir) " + news" else ""); hc = if (dir > 0) GREEN else RED }
                v.setTextViewText(R.id.s0_hint, hint)
                v.setTextColor(R.id.s0_hint, hc)
                v.setTextViewText(R.id.w_advice, adviceText(e, e.getInt("digits")))
                v.setTextViewText(R.id.w_out, lines(e.optJSONArray("out")))
                v.setTextViewText(R.id.w_now, lines(e.optJSONArray("now")))
                v.setTextViewText(R.id.w_next, lines(e.optJSONArray("next")))
            }
            val g = c.optJSONObject("g")
            if (g != null) {
                v.setTextViewText(R.id.s1_line, tfLine(g.getJSONArray("tf")))
                val gg = g.optInt("good", 0)
                val gb = g.optInt("bad", 0)
                v.setTextViewText(R.id.s1_hint, "news ▲ $gg good  ▼ $gb bad")
            }
            val nn = c.optString("newNews", "")
            val nt = c.optLong("newNewsTime", 0L)
            if (nn.isNotEmpty() && System.currentTimeMillis() - nt < 30 * 60_000L) {
                v.setTextViewText(R.id.w_warn, "🆕 New news re-read: $nn")
                v.setViewVisibility(R.id.w_warn, View.VISIBLE)
            } else {
                v.setViewVisibility(R.id.w_warn, View.GONE)
            }
        }
        val mgr = AppWidgetManager.getInstance(ctx)
        mgr.updateAppWidget(ComponentName(ctx, MarketWidget::class.java), v)
    }
}
