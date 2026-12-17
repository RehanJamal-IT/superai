package com.rehan.superai

import android.content.Context
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import org.json.JSONObject
import java.time.Instant
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs

/**
 * 📰 Market briefing - opens by itself when you open SuperAI.
 *  - prices now (and how much they moved since your last visit today)
 *  - high-impact news coming in the next 24 h, Dubai time, with what it usually does to EUR/USD, gold, silver
 *  - first visit of the day: news that already came out earlier today
 *  - visit again later the same day: what came out and what moved SINCE your last visit
 *  - latest headlines (Bloomberg, FXStreet, ...)
 *  - English or Urdu, read aloud with the phone's voice (Speech), AI Urdu translation of the headlines.
 * All rules-based on the phone; the AI (Gemma) is only used for the optional headline translation.
 */
object Briefing {
    data class Section(val title: String, val lines: List<String>, val speak: Boolean = true, val warn: Boolean = false)
    data class Result(val time: Long, val en: List<Section>, val ur: List<Section>, val heads: List<Headline>,
                      val sinceLast: Long, val loadingNews: Boolean)

    // ------------------------------------------------------------- settings (own file, Store is untouched)
    private fun prefs(ctx: Context) = ctx.getSharedPreferences("superai_brief", Context.MODE_PRIVATE)
    fun autoShow(ctx: Context) = prefs(ctx).getBoolean("autoShow", true)
    fun setAutoShow(ctx: Context, v: Boolean) = prefs(ctx).edit().putBoolean("autoShow", v).apply()
    fun autoSpeak(ctx: Context) = prefs(ctx).getBoolean("autoSpeak", true)
    fun setAutoSpeak(ctx: Context, v: Boolean) = prefs(ctx).edit().putBoolean("autoSpeak", v).apply()
    fun urdu(ctx: Context) = prefs(ctx).getBoolean("urdu", true)
    fun setUrdu(ctx: Context, v: Boolean) = prefs(ctx).edit().putBoolean("urdu", v).apply()

    fun lastVisit(ctx: Context) = prefs(ctx).getLong("lastShown", 0L)
    fun lastPrices(ctx: Context): Map<String, Double> = try {
        val o = JSONObject(prefs(ctx).getString("lastPrices", "{}") ?: "{}")
        o.keys().asSequence().associateWith { o.getDouble(it) }
    } catch (_: Exception) { emptyMap() }

    fun markShown(ctx: Context, now: Long, quotes: Map<String, Quote>) {
        val o = JSONObject()
        quotes.forEach { (k, q) -> if (!q.price.isNaN()) o.put(k, q.price) }
        val e = prefs(ctx).edit().putLong("lastShown", now)
        if (o.length() > 0) e.putString("lastPrices", o.toString())
        e.apply()
    }

    /** Show by itself: first open of the day, or 20+ minutes since the last briefing. */
    fun shouldAutoShow(ctx: Context, now: Long): Boolean {
        if (!autoShow(ctx)) return false
        val last = lastVisit(ctx)
        return last == 0L || !sameDay(last, now) || now - last > 20 * 60_000L
    }

    // ------------------------------------------------------------- time helpers (Dubai)
    private fun day(ms: Long) = Instant.ofEpochMilli(ms).atZone(Market.DUBAI).toLocalDate()
    fun sameDay(a: Long, b: Long) = day(a) == day(b)
    private fun hm(ms: Long): String = DateTimeFormatter.ofPattern("HH:mm", Locale.ENGLISH).format(Instant.ofEpochMilli(ms).atZone(Market.DUBAI))
    private fun hour(ms: Long) = Instant.ofEpochMilli(ms).atZone(Market.DUBAI).hour

    private fun whenEn(t: Long, now: Long): String {
        val d = day(t).toEpochDay() - day(now).toEpochDay()
        val prefix = when (d) {
            0L -> ""
            1L -> "Tomorrow "
            else -> DateTimeFormatter.ofPattern("EEE ", Locale.ENGLISH).format(Instant.ofEpochMilli(t).atZone(Market.DUBAI))
        }
        return prefix + hm(t)
    }

    private val UR_DAYS = mapOf(1 to "پیر", 2 to "منگل", 3 to "بدھ", 4 to "جمعرات", 5 to "جمعہ", 6 to "ہفتہ", 7 to "اتوار")
    private fun whenUr(t: Long, now: Long): String {
        val d = day(t).toEpochDay() - day(now).toEpochDay()
        val prefix = when (d) {
            0L -> "آج"
            1L -> "کل"
            else -> UR_DAYS[day(t).dayOfWeek.value] ?: ""
        }
        return "$prefix ${hm(t)}"
    }

    private fun countdownEn(t: Long, now: Long): String {
        val m = ((t - now) / 60_000).toInt()
        return when {
            m < 0 -> "${-m} min ago"
            m < 60 -> "in $m min"
            else -> "in ${m / 60} h ${m % 60} min"
        }
    }

    private fun countdownUr(t: Long, now: Long): String {
        val m = ((t - now) / 60_000).toInt()
        return when {
            m < 0 -> "${-m} منٹ پہلے"
            m < 60 -> "$m منٹ بعد"
            else -> "${m / 60} گھنٹے ${m % 60} منٹ بعد"
        }
    }

    private fun pct(x: Double) = "%+.2f%%".format(Locale.ROOT, x)

    private val UR_NAMES = mapOf("EURUSD" to "یورو/ڈالر (EUR/USD)", "GOLD" to "سونا (Gold)",
        "SILVER" to "چاندی (Silver)", "WHEAT" to "گندم (Wheat)")

    // ------------------------------------------------------------- what a news event usually does
    private data class Kind(val en: String, val ur: String, val mode: Int)   // mode 0 normal, 1 inverse (unemployment), 2 speech

    private fun kind(title: String): Kind {
        val t = title.lowercase(Locale.ROOT)
        return when {
            listOf("unemployment rate", "unemployment claims", "jobless").any { t.contains(it) } ->
                Kind("Jobs data (unemployment)", "بے روزگاری کا ڈیٹا", 1)
            listOf("non-farm", "nfp", "employment change", "payroll", "jolts", "adp").any { t.contains(it) } ->
                Kind("Jobs data", "نوکریوں کا ڈیٹا", 0)
            listOf("cpi", "ppi", "pce", "inflation", "price index").any { t.contains(it) } ->
                Kind("Inflation data", "مہنگائی کا ڈیٹا", 0)
            listOf("rate decision", "interest rate", "cash rate", "refinancing", "federal funds", "rate statement").any { t.contains(it) } ->
                Kind("Interest-rate decision", "شرح سود کا فیصلہ", 0)
            listOf("speaks", "press conference", "minutes", "testifies", "fomc", "statement").any { t.contains(it) } ->
                Kind("Central-bank speech / minutes", "مرکزی بینک کا بیان", 2)
            t.contains("gdp") -> Kind("Economic growth (GDP)", "معاشی ترقی (GDP)", 0)
            t.contains("retail sales") -> Kind("Consumer spending (retail sales)", "خریداری کا ڈیٹا (ریٹیل سیلز)", 0)
            listOf("pmi", "ism").any { t.contains(it) } -> Kind("Business activity (PMI)", "کاروباری سرگرمی (PMI)", 0)
            listOf("confidence", "sentiment").any { t.contains(it) } -> Kind("Confidence survey", "اعتماد کا سروے", 0)
            else -> Kind("Economic data", "معاشی ڈیٹا", 0)
        }
    }

    private fun effectEn(ccy: String) = when (ccy) {
        "USD" -> "EUR/USD, gold and silver usually fall"
        "EUR" -> "EUR/USD usually rises"
        "CNY" -> "gold and silver often rise (more demand from China)"
        else -> "your symbols move only a little ($ccy pairs move most)"
    }

    private fun effectUr(ccy: String) = when (ccy) {
        "USD" -> "یورو/ڈالر، سونا اور چاندی عموماً نیچے جاتے ہیں"
        "EUR" -> "یورو/ڈالر عموماً اوپر جاتا ہے"
        "CNY" -> "سونا اور چاندی اکثر اوپر جاتے ہیں (چین کی مانگ بڑھتی ہے)"
        else -> "آپ کے سمبلز پر اثر کم ہوتا ہے (زیادہ اثر $ccy والے جوڑوں پر)"
    }

    private fun impactEn(e: Event): String {
        val k = kind(e.title)
        val cond = when (k.mode) { 1 -> "Lower than forecast"; 2 -> "A hawkish tone (talk of higher rates)"; else -> "Higher than forecast" }
        return "${k.en}. $cond → ${e.country} stronger → ${effectEn(e.country)}. The opposite result → the opposite move."
    }

    private fun impactUr(e: Event): String {
        val k = kind(e.title)
        val cond = when (k.mode) { 1 -> "نتیجہ توقع سے کم آئے"; 2 -> "لہجہ سخت ہو (شرح سود بڑھانے کی بات)"; else -> "نتیجہ توقع سے زیادہ آئے" }
        return "${k.ur}۔ اگر $cond تو ${e.country} مضبوط ہوتا ہے اور ${effectUr(e.country)}۔ الٹا نتیجہ آئے تو الٹا اثر۔"
    }

    private fun fcEn(e: Event) = listOfNotNull(e.forecast.takeIf { it.isNotBlank() }?.let { "forecast $it" },
        e.previous.takeIf { it.isNotBlank() }?.let { "previous $it" }).joinToString(", ")

    private fun fcUr(e: Event) = listOfNotNull(e.forecast.takeIf { it.isNotBlank() }?.let { "توقع $it" },
        e.previous.takeIf { it.isNotBlank() }?.let { "پچھلا $it" }).joinToString("، ")

    private fun dot(e: Event) = if (e.impact == "High") "🔴" else "🟠"

    // ------------------------------------------------------------- build the briefing
    fun build(now: Long, name: String, quotes: Map<String, Quote>, analyses: Map<String, Analysis>, events: List<Event>,
              heads: List<Headline>, lastVisit: Long, lastPrices: Map<String, Double>, loadingNews: Boolean): Result {
        val sameDayVisit = lastVisit > 0 && sameDay(lastVisit, now) && now - lastVisit > 60_000
        val ccys = Market.SYMBOLS.flatMap { it.ccy }.toSet()
        fun important(e: Event) = e.impact == "High" && e.country in ccys ||
            e.impact == "Medium" && e.country in setOf("USD", "EUR")

        val en = ArrayList<Section>()
        val ur = ArrayList<Section>()

        // greeting
        val h = hour(now)
        val gEn = when { h < 12 -> "Good morning"; h < 17 -> "Good afternoon"; else -> "Good evening" }
        val gUr = when { h < 12 -> "صبح بخیر"; h < 17 -> "سہ پہر بخیر"; else -> "شام بخیر" }
        val nameUr = if (name.equals("Rehan", true)) "ریحان" else name
        en += Section("$gEn, $name", listOf("Market briefing, ${whenEn(now, now)} Dubai time." +
            if (sameDayVisit) " Welcome back - here is what changed since ${hm(lastVisit)}." else ""))
        ur += Section("$gUr، $nameUr", listOf("مارکیٹ بریفنگ، دبئی وقت ${hm(now)}۔" +
            if (sameDayVisit) " خوش آمدید، ${hm(lastVisit)} کے بعد سے یہ تبدیلیاں ہوئی ہیں۔" else ""))

        if (quotes.isEmpty() && events.isEmpty()) {
            en += Section("⚠ No internet", listOf("Prices and news could not be loaded. Check the connection and tap 🔄."), warn = true)
            ur += Section("⚠ انٹرنیٹ نہیں", listOf("قیمتیں اور خبریں لوڈ نہیں ہو سکیں۔ کنکشن چیک کریں اور 🔄 دبائیں۔"), warn = true)
            return Result(now, en, ur, emptyList(), if (sameDayVisit) lastVisit else 0L, loadingNews)
        }

        // ⚠ big news very close (or just out)
        val close = events.filter { it.impact == "High" && it.country in ccys && it.time > now - 30 * 60_000L && it.time < now + 60 * 60_000L }
        if (close.isNotEmpty()) {
            en += Section("⚠ Careful now", close.map {
                "${it.country} ${it.title} ${countdownEn(it.time, now)} (${hm(it.time)}). Don't open new trades from 30 min before until 30 min after - spreads widen and price can jump."
            }, warn = true)
            ur += Section("⚠ ابھی احتیاط کریں", close.map {
                "${it.country} ${it.title} ${countdownUr(it.time, now)} (${hm(it.time)})۔ خبر سے 30 منٹ پہلے سے 30 منٹ بعد تک نئی ٹریڈ نہ کھولیں، اس وقت اسپریڈ بڑھ جاتا ہے اور قیمت اچانک اچھل سکتی ہے۔"
            }, warn = true)
        }

        // 💹 prices
        val pEn = ArrayList<String>(); val pUr = ArrayList<String>()
        for (s in Market.SYMBOLS) {
            val q = quotes[s.key] ?: continue
            val since = lastPrices[s.key]?.takeIf { sameDayVisit && it > 0 && !q.price.isNaN() }?.let { (q.price / it - 1) * 100 }
            val a = analyses[s.key]
            var le = "${s.name}: ${Market.fmt(q.price, s.digits)} (today ${pct(q.changePct)}"
            var lu = "${UR_NAMES[s.key] ?: s.name}: ${Market.fmt(q.price, s.digits)} (آج ${pct(q.changePct)}"
            if (since != null) { le += ", since ${hm(lastVisit)} ${pct(since)}"; lu += "، ${hm(lastVisit)} سے اب تک ${pct(since)}" }
            le += ")"; lu += ")"
            if (a != null) {
                le += ", trend ${a.bias.lowercase(Locale.ROOT)}"
                lu += "، رجحان " + when (a.bias) { "BULLISH" -> "اوپر کا"; "BEARISH" -> "نیچے کا"; else -> "درمیانہ" }
            }
            if (since != null && abs(since) >= (if (s.key == "EURUSD") 0.25 else 0.6)) {
                le += " - big move!"; lu += " - بڑی حرکت!"
            }
            pEn += le; pUr += lu
        }
        if (pEn.isNotEmpty()) {
            en += Section(if (sameDayVisit) "💹 Prices (and change since ${hm(lastVisit)})" else "💹 Prices now", pEn)
            ur += Section(if (sameDayVisit) "💹 قیمتیں (${hm(lastVisit)} سے اب تک کی تبدیلی)" else "💹 موجودہ قیمتیں", pUr)
        }

        // 📌 news that already came out (since last visit, or earlier today on the first visit)
        val from = if (sameDayVisit) lastVisit else day(now).atStartOfDay(Market.DUBAI).toInstant().toEpochMilli()
        val out = events.filter { important(it) && it.time in (from + 1)..now }.takeLast(8)
        if (out.isNotEmpty()) {
            en += Section(if (sameDayVisit) "📌 Released since your last visit" else "📌 Already released today", out.map {
                "${dot(it)} ${hm(it.time)} ${it.country} ${it.title}" + fcEn(it).let { f -> if (f.isNotEmpty()) " ($f)" else "" } +
                    ". The price change above shows how the market reacted."
            })
            ur += Section(if (sameDayVisit) "📌 آپ کے پچھلے وزٹ کے بعد آنے والی خبریں" else "📌 آج پہلے آ چکی خبریں", out.map {
                "${dot(it)} ${hm(it.time)} پر ${it.country} ${it.title} آئی" + fcUr(it).let { f -> if (f.isNotEmpty()) " ($f)" else "" } +
                    "۔ اوپر قیمتوں کی تبدیلی سے مارکیٹ کا ردِعمل دیکھیں۔"
            })
        }

        // ⏰ coming up (next 24 h)
        val next = events.filter { it.time > now && it.time < now + 24 * 3600_000L && important(it) }.take(10)
        if (next.isNotEmpty()) {
            en += Section("⏰ Coming up (next 24 hours)", next.map {
                "${dot(it)} ${whenEn(it.time, now)} (${countdownEn(it.time, now)}) ${it.country} ${it.title}" +
                    fcEn(it).let { f -> if (f.isNotEmpty()) " - $f" else "" } + ". Impact: ${impactEn(it)}"
            })
            ur += Section("⏰ آنے والی خبریں (اگلے 24 گھنٹے)", next.map {
                "${dot(it)} ${whenUr(it.time, now)} (${countdownUr(it.time, now)}): ${it.country} ${it.title}" +
                    fcUr(it).let { f -> if (f.isNotEmpty()) "، $f" else "" } + "۔ اثر: ${impactUr(it)}"
            })
        } else if (events.isNotEmpty()) {
            en += Section("⏰ Coming up", listOf("No high-impact news for your symbols in the next 24 hours."))
            ur += Section("⏰ آنے والی خبریں", listOf("اگلے 24 گھنٹوں میں آپ کے سمبلز کے لیے کوئی بڑی خبر نہیں۔"))
        }

        // 📰 headlines
        val rel = heads.filter { hd -> val t = hd.title.lowercase(Locale.ROOT); Market.SYMBOLS.any { s -> s.kw.any { t.contains(it) } } }
        val newer = (if (sameDayVisit) rel.filter { it.time > lastVisit } else rel.filter { it.time > now - 12 * 3600_000L }).take(8)
        when {
            newer.isNotEmpty() -> {
                en += Section(if (sameDayVisit) "📰 New headlines since ${hm(lastVisit)}" else "📰 Latest headlines",
                    newer.map { "${hm(it.time)} [${it.source}] ${it.title}" })
                ur += Section(if (sameDayVisit) "📰 ${hm(lastVisit)} کے بعد کی تازہ خبریں (انگریزی میں، اردو ترجمے کے لیے 🧠 بٹن دبائیں)"
                    else "📰 تازہ خبریں (انگریزی میں، اردو ترجمے کے لیے 🧠 بٹن دبائیں)",
                    newer.map { "${hm(it.time)} [${it.source}] ${it.title}" }, speak = false)
                ur += Section("", listOf("${newer.size} تازہ خبریں اسکرین پر ہیں۔ اردو ترجمے کے لیے نیچے والا بٹن دبائیں۔"))
            }
            loadingNews -> {
                en += Section("📰 Headlines", listOf("Loading headlines…"), speak = false)
                ur += Section("📰 خبریں", listOf("خبریں لوڈ ہو رہی ہیں…"), speak = false)
            }
            else -> {
                en += Section("📰 Headlines", listOf(if (sameDayVisit) "No new headlines about your symbols since ${hm(lastVisit)}." else "No fresh headlines found."))
                ur += Section("📰 خبریں", listOf(if (sameDayVisit) "${hm(lastVisit)} کے بعد آپ کے سمبلز کی کوئی نئی خبر نہیں۔" else "کوئی تازہ خبر نہیں ملی۔"))
            }
        }

        en += Section("", listOf("Information only, not financial advice. Always use a stop-loss and risk only 1-2% per trade."))
        ur += Section("", listOf("یہ صرف معلومات ہے، مالی مشورہ نہیں۔ ہمیشہ اسٹاپ لاس لگائیں اور ایک ٹریڈ پر 1 سے 2 فیصد سے زیادہ رسک نہ لیں۔"))
        return Result(now, en, ur, newer, if (sameDayVisit) lastVisit else 0L, loadingNews)
    }

    // ------------------------------------------------------------- 🚦 "Can I trade now?" (Markets screen, design A)
    data class TradeStatus(val state: String, val title: String, val sub: String, val nextWhen: String,
                           val nextTitle: String, val nextSub: String, val impact: String)

    private fun durShort(m: Long, urdu: Boolean) = when {
        m < 60 -> if (urdu) "$m منٹ" else "$m MIN"
        m < 48 * 60 -> if (urdu) "${m / 60} گھنٹے" else "${m / 60} H"
        else -> if (urdu) "${m / 1440} دن" else "${m / 1440} D"
    }

    /** clear = no high-impact news for these symbols within 3 h; soon = within 3 h; blocked = 30 min before .. 30 min after. */
    fun tradeStatus(events: List<Event>, now: Long, urdu: Boolean, symbols: List<Sym>): TradeStatus {
        val ccy = symbols.flatMap { it.ccy }.toSet()
        val e = events.filter { it.impact == "High" && it.country in ccy && it.time > now - 30 * 60_000L }.minByOrNull { it.time }
            ?: return TradeStatus("clear", if (urdu) "ہاں" else "Yes",
                if (urdu) "اس ہفتے کوئی بڑی خبر نہیں" else "no big news this week", "-",
                if (urdu) "کوئی بڑی خبر نہیں" else "No big news", "", "")
        val mins = (e.time - now) / 60_000
        val state = when { mins <= 30 -> "blocked"; mins <= 180 -> "soon"; else -> "clear" }
        val title = when (state) {
            "blocked" -> if (urdu) "نہیں" else "No"
            "soon" -> if (urdu) "احتیاط" else "Careful"
            else -> if (urdu) "ہاں" else "Yes"
        }
        val sub = when (state) {
            "blocked" -> if (urdu) "${hm(e.time + 30 * 60_000L)} تک رکیں" else "wait until ${hm(e.time + 30 * 60_000L)}"
            "soon" -> if (urdu) "بڑی خبر ${countdownUr(e.time, now)}" else "big news ${countdownEn(e.time, now)}"
            else -> if (urdu) "اگلے ${durShort(mins - 30, true)} صاف" else "clear for ${durShort(mins - 30, false).lowercase(Locale.ROOT)}"
        }
        val nextWhen = if (mins <= 0) (if (urdu) "ابھی" else "NOW") else durShort(mins, urdu)
        val nextTitle = "${e.country} ${e.title} · " + if (urdu) whenUr(e.time, now) else whenEn(e.time, now)
        val pause = "${hm(e.time - 30 * 60_000L)}–${hm(e.time + 30 * 60_000L)}"
        val nextSub = if (urdu) (if (e.forecast.isNotBlank()) "توقع ${e.forecast} · " else "") + "$pause نئی ٹریڈ نہیں"
                      else (if (e.forecast.isNotBlank()) "Forecast ${e.forecast} · " else "") + "pause $pause"
        return TradeStatus(state, title, sub, nextWhen, nextTitle, nextSub, if (urdu) impactUr(e) else impactEn(e))
    }

    /** "News this week" list: high-impact for these symbols + medium USD/EUR, from today until 7 days ahead. */
    data class WeekItem(val e: Event, val whenText: String, val hits: String, val past: Boolean)

    fun newsThisWeek(events: List<Event>, now: Long, urdu: Boolean, symbols: List<Sym>): List<WeekItem> {
        val ccy = symbols.flatMap { it.ccy }.toSet()
        val start = day(now).atStartOfDay(Market.DUBAI).toInstant().toEpochMilli()
        return events.filter {
            it.time >= start && it.time < now + 7 * 86_400_000L &&
                (it.impact == "High" && it.country in ccy || it.impact == "Medium" && it.country in setOf("USD", "EUR") && it.country in ccy)
        }.sortedBy { it.time }.filter { it.time > now - 2 * 3600_000L }.take(8).map { e ->
            val hits = symbols.filter { e.country in it.ccy }.joinToString(" · ") { it.name.substringBefore(" (") }
            WeekItem(e, if (urdu) whenUr(e.time, now) else whenEn(e.time, now), hits, e.time < now)
        }
    }

    // ------------------------------------------------------------- 🚦 news filter (Markets cards + notifications)
    fun impactText(e: Event, urdu: Boolean) = if (urdu) impactUr(e) else impactEn(e)

    /** News filter for one symbol: (blocked now?, explanation) - null when no big news in the next 3 hours.
     *  Blocked = from 30 min before until 30 min after a high-impact event for the symbol's currencies. */
    fun newsStatus(s: Sym, events: List<Event>, now: Long, urdu: Boolean): Pair<Boolean, String>? {
        val e = events.firstOrNull { it.impact == "High" && it.country in s.ccy &&
            it.time > now - 30 * 60_000L && it.time < now + 3 * 3600_000L } ?: return null
        val blocked = e.time - now <= 30 * 60_000L
        val from = hm(e.time - 30 * 60_000L)
        val safe = hm(e.time + 30 * 60_000L)
        val text = if (urdu) {
            if (blocked) "🔴 نیوز فلٹر: ابھی نئی ٹریڈ نہ کھولیں۔ ${e.country} ${e.title} ${countdownUr(e.time, now)} (${hm(e.time)})۔ $safe کے بعد دوبارہ ٹریڈ کر سکتے ہیں۔\nاثر: ${impactUr(e)}"
            else "🟠 اگلی بڑی خبر: ${e.country} ${e.title} ${countdownUr(e.time, now)} (${hm(e.time)})۔ $from سے $safe تک نئی ٹریڈ نہ کھولیں۔\nاثر: ${impactUr(e)}"
        } else {
            if (blocked) "🔴 News filter: don't open new trades now. ${e.country} ${e.title} ${countdownEn(e.time, now)} (${hm(e.time)}). Trading OK again after $safe.\nImpact: ${impactEn(e)}"
            else "🟠 Next big news: ${e.country} ${e.title} ${countdownEn(e.time, now)} (${hm(e.time)}). No new trades from $from to $safe.\nImpact: ${impactEn(e)}"
        }
        return blocked to text
    }

    /** Text for the phone's voice (sections marked speak=false are skipped). */
    fun speech(sections: List<Section>): String = sections.filter { it.speak }.joinToString("\n") { s ->
        (if (s.title.isNotBlank()) s.title + ".\n" else "") + s.lines.joinToString("\n")
    }.replace("→", ",").replace("🔴", "").replace("🟠", "")

    /** Prompt for the phone's AI: translate the headlines into Urdu and say what they mean. */
    fun translatePrompt(heads: List<Headline>): String = buildString {
        append("Translate these financial news headlines into simple Urdu (Urdu script). ")
        append("Number them 1, 2, 3 like the list. Keep names like EUR/USD, Fed, ECB, CPI in English. ")
        append("After the list, write 2-3 short sentences in Urdu: what these headlines together mean for EUR/USD, gold and silver. ")
        append("Write ONLY Urdu, no English sentences.\n\n")
        heads.forEachIndexed { i, hd -> append(i + 1).append(". ").append(hd.title).append("\n") }
    }
}

// =============================================================== screen
private val BGold = Color(0xFFD4A017)
private val BBg = Color(0xFF0F1117)
private val BPanel = Color(0xFF171A23)
private val BGrey = Color(0xFF9AA3B8)

@Composable
fun BriefingDialog(vm: AppViewModel) {
    val ctx = LocalContext.current
    val r = vm.brief
    Dialog(onDismissRequest = { vm.closeBriefing() }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.fillMaxSize(), color = BBg) {
            Column(Modifier.fillMaxSize().padding(14.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(if (vm.briefUrdu) "📰 مارکیٹ بریفنگ" else "📰 Market briefing", color = BGold,
                        fontWeight = FontWeight.Bold, fontSize = 20.sp, modifier = Modifier.weight(1f))
                    TextButton(onClick = { vm.openBriefing(force = true) }, enabled = !vm.briefBusy) { Text("🔄", fontSize = 18.sp) }
                    TextButton(onClick = { vm.closeBriefing() }) { Text("✕", color = BGold, fontSize = 20.sp) }
                }
                // language
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (vm.briefUrdu) {
                        Button(onClick = { }) { Text("اردو") }
                        OutlinedButton(onClick = { vm.changeBriefUrdu(false) }) { Text("English") }
                    } else {
                        OutlinedButton(onClick = { vm.changeBriefUrdu(true) }) { Text("اردو") }
                        Button(onClick = { }) { Text("English") }
                    }
                    Spacer(Modifier.weight(1f))
                    // voice
                    if (r != null) {
                        val mine = Speech.current == r.time
                        when {
                            mine && Speech.state == "speaking" -> {
                                TextButton(onClick = { Speech.pause() }) { Text("⏸", color = BGold, fontSize = 18.sp) }
                                TextButton(onClick = { Speech.stop() }) { Text("⏹", color = BGold, fontSize = 18.sp) }
                            }
                            mine && Speech.state == "paused" -> {
                                TextButton(onClick = { vm.speakBrief() }) { Text("▶", color = BGold, fontSize = 18.sp) }
                                TextButton(onClick = { Speech.stop() }) { Text("⏹", color = BGold, fontSize = 18.sp) }
                            }
                            else -> TextButton(onClick = { vm.speakBrief() }) {
                                Text(if (vm.briefUrdu) "🔊 سنیں" else "🔊 Listen", color = BGold, fontSize = 15.sp)
                            }
                        }
                    }
                }
                if (r != null && Speech.current == r.time && Speech.note.isNotEmpty())
                    Text(Speech.note, color = Color(0xFFF08C00), fontSize = 12.sp)
                if (vm.briefBusy) {
                    LinearProgressIndicator(Modifier.fillMaxWidth().padding(vertical = 6.dp))
                    Text(if (vm.briefUrdu) "تازہ معلومات لوڈ ہو رہی ہیں…" else "Loading live data…", color = BGrey, fontSize = 12.sp)
                }
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                    if (r == null) {
                        Text(if (vm.briefUrdu) "ایک لمحہ…" else "One moment…", color = BGrey, modifier = Modifier.padding(top = 20.dp))
                    } else {
                        val sections = if (vm.briefUrdu) r.ur else r.en
                        SelectionContainer {
                            Column {
                                sections.forEach { s ->
                                    Card(Modifier.fillMaxWidth().padding(vertical = 5.dp),
                                        colors = CardDefaults.cardColors(containerColor = if (s.warn) Color(0xFF3A2410) else BPanel)) {
                                        Column(Modifier.padding(12.dp)) {
                                            if (s.title.isNotBlank()) Text(s.title, color = if (s.warn) Color(0xFFF0A040) else BGold,
                                                fontWeight = FontWeight.Bold, fontSize = 16.sp)
                                            s.lines.forEach { l ->
                                                Text(l, color = Color.White, fontSize = 15.sp, lineHeight = 22.sp,
                                                    modifier = Modifier.padding(top = 4.dp))
                                            }
                                        }
                                    }
                                }
                                if (vm.briefAi.isNotBlank()) {
                                    Card(Modifier.fillMaxWidth().padding(vertical = 5.dp),
                                        colors = CardDefaults.cardColors(containerColor = Color(0xFF14283D))) {
                                        Column(Modifier.padding(12.dp)) {
                                            Text("🧠 اردو ترجمہ اور مطلب", color = BGold, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                                            Text(clean(vm.briefAi), color = Color.White, fontSize = 15.sp, lineHeight = 23.sp,
                                                modifier = Modifier.padding(top = 4.dp))
                                        }
                                    }
                                }
                            }
                        }
                        if (r.heads.isNotEmpty()) {
                            Spacer(Modifier.height(6.dp))
                            Button(onClick = { vm.translateBriefHeadlines() }, enabled = !vm.briefAiBusy && AiEngine.isLoaded,
                                modifier = Modifier.fillMaxWidth(),
                                colors = ButtonDefaults.buttonColors(containerColor = BGold)) {
                                Text(if (vm.briefAiBusy) "🧠 ترجمہ ہو رہا ہے…" else "🧠 خبروں کا اردو ترجمہ (AI)", color = Color.Black)
                            }
                            if (!AiEngine.isLoaded) Text(
                                if (vm.hasModel()) "AI brain is still loading - try again in a few seconds." else "Import an AI model in Settings for the Urdu translation.",
                                color = BGrey, fontSize = 12.sp)
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(if (vm.briefUrdu) "ایپ کھلتے ہی بریفنگ دکھائیں" else "Show when the app opens",
                            color = BGrey, fontSize = 13.sp, modifier = Modifier.weight(1f))
                        Switch(checked = vm.briefAutoShow, onCheckedChange = { vm.changeBriefAutoShow(it) })
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(if (vm.briefUrdu) "خود بخود آواز میں سنائیں" else "Read aloud automatically",
                            color = BGrey, fontSize = 13.sp, modifier = Modifier.weight(1f))
                        Switch(checked = vm.briefAutoSpeak, onCheckedChange = { vm.changeBriefAutoSpeak(it) })
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { vm.closeBriefing(); vm.tab = 1 }, modifier = Modifier.weight(1f)) {
                        Text(if (vm.briefUrdu) "📊 مارکیٹس" else "📊 Markets")
                    }
                    Button(onClick = { vm.closeBriefing() }, modifier = Modifier.weight(1f)) {
                        Text(if (vm.briefUrdu) "بند کریں" else "Close")
                    }
                }
            }
        }
    }
}
