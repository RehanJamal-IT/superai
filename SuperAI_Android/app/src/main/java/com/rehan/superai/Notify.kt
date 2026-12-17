package com.rehan.superai

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.Constraints
import androidx.work.NetworkType
import java.util.concurrent.TimeUnit

/** Phone notifications: price alerts, "trade plan READY", high-impact news in 30 min. */
object Notify {
    const val CHANNEL = "superai_markets"

    fun setup(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CHANNEL) == null) {
            nm.createNotificationChannel(NotificationChannel(CHANNEL, "Market alerts", NotificationManager.IMPORTANCE_HIGH)
                .apply { description = "Price alerts, READY trade plans and big news" })
        }
    }

    fun allowed(ctx: Context) = ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) ==
        PackageManager.PERMISSION_GRANTED

    fun show(ctx: Context, title: String, text: String, id: Int = (System.currentTimeMillis() % 100000).toInt()) {
        if (!allowed(ctx)) return
        setup(ctx)
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java).apply { putExtra("tab", 1) },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(ctx, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(title)
            .setContentText(text.lineSequence().firstOrNull() ?: text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        try { NotificationManagerCompat.from(ctx).notify(id, n) } catch (_: SecurityException) { }
    }

    /** Background check every 15 minutes (Android's minimum), also when the app is closed. */
    fun schedule(ctx: Context) {
        val req = PeriodicWorkRequestBuilder<MarketWorker>(15, TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("superai_market_watch", ExistingPeriodicWorkPolicy.UPDATE, req)
    }
}

/** Runs in the background: checks price alerts, READY trade plans and upcoming big news. */
class MarketWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        val store = Store(applicationContext)
        try { Watch.check(applicationContext, store, plans = store.notifyPlans) } catch (_: Exception) { return Result.retry() }
        return Result.success()
    }
}

/** Shared by the app (every few seconds while open) and the background worker. */
object Watch {
    /** Returns messages that were notified. */
    fun check(ctx: Context, store: Store, plans: Boolean, quotes: Map<String, Quote> = emptyMap(),
              events: List<Event>? = null): List<String> {
        val out = ArrayList<String>()
        // 1) price alerts
        val alerts = store.loadAlerts().toMutableList()
        var changed = false
        for ((i, a) in alerts.withIndex()) {
            if (a.triggered != 0L) continue
            val s = Market.SYMBOLS.firstOrNull { it.key == a.key } ?: continue
            val price = quotes[s.key]?.price ?: try { Market.quote(s).price } catch (_: Exception) { continue }
            if (Pro.crossed(a, price)) {
                alerts[i] = a.copy(triggered = System.currentTimeMillis(), priceThen = price)
                changed = true
                val msg = "${s.name} is ${a.cond} ${Market.fmt(a.level, s.digits)} (now ${Market.fmt(price, s.digits)})" +
                    if (a.note.isNotBlank()) " - ${a.note}" else ""
                Notify.show(ctx, "🔔 Price alert", msg, (a.id % 100000).toInt())
                try { store.logTask("🔔 Alert hit", msg) } catch (_: Exception) { }
                out += msg
            }
        }
        if (changed) store.saveAlerts(alerts)
        // 2) big news in the next 30 minutes
        val ev = events ?: try { Market.calendar() } catch (_: Exception) { emptyList() }
        val now = System.currentTimeMillis()
        if (store.notifyNews) for (e in ev) {
            if (e.impact != "High" || e.time < now || e.time - now > 35 * 60_000) continue
            val key = "${e.title}|${e.time}"
            if (store.wasNotified(key)) continue
            store.markNotified(key)
            val urdu = try { Briefing.urdu(ctx) } catch (_: Exception) { false }
            val msg = if (urdu) "${e.country} ${e.title} دبئی وقت ${Market.dubai(e.time)} پر (توقع ${e.forecast.ifBlank { "-" }})۔ " +
                    "خبر سے 30 منٹ پہلے سے 30 منٹ بعد تک نئی ٹریڈ نہ کھولیں۔\nاثر: ${Briefing.impactText(e, true)}"
                else "${e.country} ${e.title} at ${Market.dubai(e.time)} (forecast ${e.forecast.ifBlank { "-" }}) - expect big moves, " +
                    "don't open new trades 30 min before/after.\nImpact: ${Briefing.impactText(e, false)}"
            Notify.show(ctx, if (urdu) "⚠️ بڑی خبر آنے والی ہے" else "⚠️ High-impact news soon", msg)
            try { store.logTask("⚠️ News warning", msg) } catch (_: Exception) { }
            out += msg
        }
        // 2b) news window over -> trading allowed again (only your symbols' currencies)
        val myCcy = Market.SYMBOLS.flatMap { it.ccy }.toSet()
        if (store.notifyNews) for (e in ev) {
            if (e.impact != "High" || e.country !in myCcy) continue
            val end = e.time + 30 * 60_000L
            if (now < end || now - end > 30 * 60_000L) continue
            val key = "clear|${e.title}|${e.time}"
            if (store.wasNotified(key)) continue
            store.markNotified(key)
            val urdu = try { Briefing.urdu(ctx) } catch (_: Exception) { false }
            val msg = if (urdu) "${e.country} ${e.title} (${Market.dubai(e.time)}) آ چکی ہے اور 30 منٹ گزر گئے۔ اب ٹریڈ کر سکتے ہیں، " +
                    "لیکن پہلے دیکھیں قیمت نے کس طرف ردِعمل دیا۔"
                else "${e.country} ${e.title} (${Market.dubai(e.time)}) is out and 30 minutes have passed. Trading is OK again - " +
                    "check how the price reacted first."
            Notify.show(ctx, if (urdu) "✅ خبر کا وقت ختم" else "✅ News window over", msg)
            out += msg
        }
        // 3) READY trade plans (needs analysis -> heavier, only when switched on)
        if (plans) for (s in Market.SYMBOLS) {
            try {
                val q = quotes[s.key] ?: Market.quote(s)
                val a = Market.analyse(s, q.price)
                val o = Market.outlook(s, q.price, a, emptyList())
                val p = Pro.plan(s, q.price, a, o, ev, store.balance, store.riskPct)
                val key = "ready|${s.key}"
                if (p.verdict == "READY" && p.setups.isNotEmpty()) {
                    if (!store.wasNotified(key, 4 * 3600_000L)) {
                        store.markNotified(key)
                        val x = p.setups[0]
                        val msg = "${x.order} at ${Market.fmt(x.entry, s.digits)}, stop-loss ${Market.fmt(x.sl, s.digits)}, " +
                            "TP1 ${Market.fmt(x.tp1, s.digits)} (outlook ${o.direction} ${o.confidence}%). Check before you trade."
                        Notify.show(ctx, "🧭 ${s.name} trade plan READY", msg, 9000 + Market.SYMBOLS.indexOf(s))
                        try { store.logTask("🧭 Plan READY", "${s.name}: $msg") } catch (_: Exception) { }
                        out += "${s.name}: $msg"
                    }
                }
            } catch (_: Exception) { }
        }
        return out
    }
}
