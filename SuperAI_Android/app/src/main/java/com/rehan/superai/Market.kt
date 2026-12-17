package com.rehan.superai

import android.util.Xml
import org.json.JSONArray
import org.json.JSONObject
import org.xmlpull.v1.XmlPullParser
import java.io.StringReader
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.concurrent.ConcurrentHashMap
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Live market data for the phone (internet needed for this part only):
 *  - prices + charts: Yahoo Finance (forex ~real-time, futures slightly delayed)
 *  - news headlines: Bloomberg, FXStreet, ForexLive, Investing.com, Kitco, CNBC, MarketWatch RSS
 *  - economic calendar: Forex Factory weekly feed
 * Analysis (trend, RSI, levels, likely ranges) is calculated on the phone, same method as SuperAI desktop.
 */
data class Sym(val key: String, val name: String, val ticker: String, val digits: Int,
               val ccy: List<String>, val kw: List<String>)

data class Bars(val t: LongArray, val o: DoubleArray, val h: DoubleArray, val l: DoubleArray, val c: DoubleArray,
                val price: Double, val prevClose: Double, val time: Long)

data class Quote(val sym: Sym, val price: Double, val changePct: Double, val time: Long, val spark: List<Double>)

data class Analysis(val trendD1: String, val trendH1: String, val scoreD1: Int, val scoreH1: Int, val rsi: Double,
                    val atr: Double, val support: Double?, val resistance: Double?,
                    val dayLow: Double, val dayHigh: Double, val weekLow: Double, val weekHigh: Double,
                    val pivots: Map<String, Double>,
                    val trendM15: String = "n/a", val trendM5: String = "n/a") {
    val bias get() = when (scoreD1 * 2 + scoreH1) { in 6..15 -> "BULLISH"; in -15..-6 -> "BEARISH"; else -> "NEUTRAL" }
}

data class Headline(val source: String, val title: String, val link: String, val time: Long)
data class Event(val title: String, val country: String, val time: Long, val impact: String,
                 val forecast: String, val previous: String)

object Market {
    val DUBAI: ZoneId = ZoneId.of("Asia/Dubai")

    val SYMBOLS = listOf(
        Sym("EURUSD", "EUR/USD", "EURUSD=X", 5, listOf("USD", "EUR"),
            listOf("eur", "euro", "ecb", "lagarde", "dollar", "usd", "fed", "powell", "fomc", "payroll", "nfp", "cpi",
                "inflation", "treasury", "yields", "tariff")),
        Sym("GOLD", "Gold (XAU)", "GC=F", 2, listOf("USD", "CNY"),
            listOf("gold", "xau", "bullion", "precious", "fed", "yields", "dollar", "safe haven", "safe-haven",
                "geopolit", "war", "central bank", "inflation")),
        Sym("SILVER", "Silver (XAG)", "SI=F", 3, listOf("USD", "CNY"),
            listOf("silver", "xag", "precious", "industrial metal", "solar", "gold")),
        Sym("WHEAT", "Wheat", "ZW=F", 2, listOf("USD"),
            listOf("wheat", "grain", "crop", "usda", "black sea", "ukraine", "russia", "harvest", "drought", "corn",
                "agricultur", "wasde")),
    )

    private fun google(q: String) = "https://news.google.com/rss/search?q=" + q + "+when:1d&hl=en-US&gl=US&ceid=US:en"

    val DEFAULT_FEEDS = listOf(
        "Bloomberg" to "https://feeds.bloomberg.com/markets/news.rss",
        "Bloomberg Econ" to "https://feeds.bloomberg.com/economics/news.rss",
        "FXStreet" to "https://www.fxstreet.com/rss/news",
        "Investing.com" to "https://www.investing.com/rss/news_1.rss",
        "Investing.com Cmdty" to "https://www.investing.com/rss/news_11.rss",
        "investingLive" to "https://investinglive.com/feed",
        "CNBC" to "https://www.cnbc.com/id/10000664/device/rss/rss.html",
        "MarketWatch" to "https://feeds.content.dowjones.io/public/rss/mw_topstories",
        "Forex Factory" to "https://www.forexfactory.com/rss/news",
        "Yahoo Finance" to "https://finance.yahoo.com/news/rssindex",
        "Nasdaq Commodities" to "https://www.nasdaq.com/feed/rssoutbound?category=Commodities",
        "Federal Reserve" to "https://www.federalreserve.gov/feeds/press_all.xml",
        "ECB" to "https://www.ecb.europa.eu/rss/press.html",
        "Google: EURUSD" to google("EURUSD+OR+%22euro+dollar%22"),
        "Google: Gold" to google("gold+price+OR+XAUUSD"),
        "Google: Fed ECB CPI" to google("Fed+OR+ECB+OR+CPI+OR+%22interest+rates%22"),
        "Google: Oil Dollar" to google("oil+prices+OR+%22US+dollar%22+OR+OPEC"),
        "Google: Wheat" to google("wheat+prices+OR+grain+market"),
    )

    /** Old / dead addresses that older versions of the app saved on the phone. They are replaced automatically. */
    private val DEAD_URLS = setOf(
        "https://www.kitco.com/rss/KitcoNews.xml",
        "https://www.dailyforex.com/rss/forexnews.xml",
        "https://www.fxempire.com/api/v1/en/articles/rss/news",
    )

    /** Backup addresses tried (in order) when the main address of a source fails. */
    private val BACKUPS: Map<String, List<String>> = mapOf(
        "FXStreet" to listOf("https://www.fxstreet.com/rss"),
        "Investing.com" to listOf("https://www.investing.com/rss/news.rss"),
        "Yahoo Finance" to listOf("https://finance.yahoo.com/rss/topstories"),
        "CNBC" to listOf("https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664"),
        "Forex Factory" to listOf(google("forex+factory+OR+%22forex%22+news")),
    )

    /** Called once when an old saved list is found: drops dead addresses and adds the new default sources. */
    fun migrateFeeds(saved: List<Pair<String, String>>): List<Pair<String, String>> {
        val keep = saved.filter { it.second !in DEAD_URLS }.toMutableList()
        for (d in DEFAULT_FEEDS) if (keep.none { it.second == d.second || it.first == d.first }) keep += d
        return keep
    }

    private const val CALENDAR = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

    // ------------------------------------------------------------- http
    class RateLimited(msg: String) : RuntimeException(msg)

    private val hostCool = ConcurrentHashMap<String, Long>()

    /** Downloads a page. Retries once on network errors / 5xx, and when a site says "too many requests" (429)
     *  it leaves that site alone for a few minutes instead of hammering it. */
    fun get(url: String, tries: Int = 2): String {
        val host = try { URL(url).host } catch (_: Exception) { url }
        val cool = hostCool[host] ?: 0L
        val now0 = System.currentTimeMillis()
        if (now0 < cool) throw RateLimited("site is busy (429) - waiting ${(cool - now0) / 1000}s")
        var last: Exception? = null
        for (n in 0 until tries) {
            val c = URL(url).openConnection() as HttpURLConnection
            try {
                c.connectTimeout = 10000
                c.readTimeout = 15000
                c.instanceFollowRedirects = true
                c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/128 Mobile Safari/537.36")
                c.setRequestProperty("Accept", "application/rss+xml, application/xml, application/json, text/xml, */*")
                val code = c.responseCode
                if (code == 429 || code == 503) {
                    val ra = c.getHeaderField("Retry-After")?.trim()?.toLongOrNull() ?: 300L
                    hostCool[host] = System.currentTimeMillis() + ra.coerceIn(60L, 900L) * 1000
                    throw RateLimited("HTTP $code (too many requests)")
                }
                if (code in 500..599 && n < tries - 1) { last = RuntimeException("HTTP $code"); Thread.sleep(700); continue }
                if (code !in 200..299) throw RuntimeException("HTTP $code")
                return c.inputStream.bufferedReader().use { it.readText() }
            } catch (e: RateLimited) {
                throw e
            } catch (e: java.io.IOException) {
                last = e
                if (n < tries - 1) Thread.sleep(600)
            } finally {
                c.disconnect()
            }
        }
        throw last ?: RuntimeException("no answer")
    }

    // ------------------------------------------------------------- prices
    fun chart(ticker: String, interval: String, range: String): Bars {
        val path = "/v8/finance/chart/" + URLEncoder.encode(ticker, "UTF-8") + "?interval=$interval&range=$range"
        val body = try { get("https://query1.finance.yahoo.com$path") } catch (_: Exception) { get("https://query2.finance.yahoo.com$path") }
        val r = JSONObject(body).getJSONObject("chart").getJSONArray("result").getJSONObject(0)
        val meta = r.getJSONObject("meta")
        val ts = r.optJSONArray("timestamp") ?: JSONArray()
        val q = r.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0)
        val oA = q.getJSONArray("open"); val hA = q.getJSONArray("high")
        val lA = q.getJSONArray("low"); val cA = q.getJSONArray("close")
        val t = ArrayList<Long>(); val o = ArrayList<Double>(); val h = ArrayList<Double>()
        val l = ArrayList<Double>(); val c = ArrayList<Double>()
        for (i in 0 until ts.length()) {
            if (cA.isNull(i) || oA.isNull(i) || hA.isNull(i) || lA.isNull(i)) continue
            t += ts.getLong(i) * 1000; o += oA.getDouble(i); h += hA.getDouble(i); l += lA.getDouble(i); c += cA.getDouble(i)
        }
        val last = c.lastOrNull() ?: Double.NaN
        val price = meta.optDouble("regularMarketPrice", last)
        val prev = meta.optDouble("chartPreviousClose", meta.optDouble("previousClose", Double.NaN))
        val time = meta.optLong("regularMarketTime", (t.lastOrNull() ?: 0L) / 1000) * 1000
        return Bars(t.toLongArray(), o.toDoubleArray(), h.toDoubleArray(), l.toDoubleArray(), c.toDoubleArray(), price, prev, time)
    }

    /** EUR/USD mid price from Kraken's public ticker (real-time, free, no key). Yahoo's EURUSD=X can lag a minute or more. */
    fun krakenEurUsd(): Double {
        val r = JSONObject(get("https://api.kraken.com/0/public/Ticker?pair=EURUSD")).getJSONObject("result")
        val k = r.keys().next()
        val o = r.getJSONObject(k)
        val ask = o.getJSONArray("a").getString(0).toDouble()
        val bid = o.getJSONArray("b").getString(0).toDouble()
        return (ask + bid) / 2
    }

    /** Only the latest price - a tiny request, used for the 1-second ticker. */
    fun livePrice(s: Sym): Double {
        if (s.key == "EURUSD") try { return krakenEurUsd() } catch (_: Exception) { }
        val now = System.currentTimeMillis() / 1000
        val path = "/v8/finance/chart/" + URLEncoder.encode(s.ticker, "UTF-8") + "?interval=1m&period1=${now - 600}&period2=$now"
        val body = try { get("https://query1.finance.yahoo.com$path") } catch (_: Exception) { get("https://query2.finance.yahoo.com$path") }
        val meta = JSONObject(body).getJSONObject("chart").getJSONArray("result").getJSONObject(0).getJSONObject("meta")
        return meta.getDouble("regularMarketPrice")
    }

    fun quote(s: Sym): Quote {
        val b = chart(s.ticker, "1m", "1d")
        val live = if (s.key == "EURUSD") try { krakenEurUsd() } catch (_: Exception) { null } else null
        val price = live ?: b.price
        val chg = if (b.prevClose.isNaN() || b.prevClose == 0.0) 0.0 else (price / b.prevClose - 1) * 100
        val spark = b.c.takeLast(240).let { if (live != null && it.isNotEmpty()) it.dropLast(1) + live else it }
        return Quote(s, price, chg, if (live != null) System.currentTimeMillis() else b.time, spark)
    }

    // ------------------------------------------------------------- indicators
    private fun ema(x: DoubleArray, n: Int): DoubleArray {
        val out = DoubleArray(x.size)
        if (x.isEmpty()) return out
        val k = 2.0 / (n + 1)
        out[0] = x[0]
        for (i in 1 until x.size) out[i] = x[i] * k + out[i - 1] * (1 - k)
        return out
    }

    private fun rsi(c: DoubleArray, n: Int = 14): Double {
        if (c.size < n + 2) return 50.0
        var up = 0.0; var dn = 0.0; val a = 1.0 / n
        for (i in 1 until c.size) {
            val d = c[i] - c[i - 1]
            up = up * (1 - a) + max(d, 0.0) * a
            dn = dn * (1 - a) + max(-d, 0.0) * a
        }
        return if (dn == 0.0) 100.0 else 100 - 100 / (1 + up / dn)
    }

    private fun atr(b: Bars, n: Int = 14): Double {
        if (b.c.size < 2) return 0.0
        var v = b.h[0] - b.l[0]; val a = 1.0 / n
        for (i in 1 until b.c.size) {
            val tr = maxOf(b.h[i] - b.l[i], abs(b.h[i] - b.c[i - 1]), abs(b.l[i] - b.c[i - 1]))
            v = v * (1 - a) + tr * a
        }
        return v
    }

    /** Trend score -4..+4 from EMA20/50/200 and slope. */
    private fun trend(c: DoubleArray): Pair<String, Int> {
        if (c.size < 30) return "n/a" to 0
        val e20 = ema(c, 20); val e50 = ema(c, 50); val e200 = ema(c, 200)
        val i = c.lastIndex
        var s = 0
        s += if (c[i] > e50[i]) 1 else -1
        s += if (e20[i] > e50[i]) 1 else -1
        if (c.size >= 200) s += if (e50[i] > e200[i]) 1 else -1
        s += if (e50[i] > e50[max(0, i - 5)]) 1 else -1
        val label = when { s >= 3 -> "STRONG UP"; s == 2 -> "UP"; s <= -3 -> "STRONG DOWN"; s == -2 -> "DOWN"; else -> "SIDEWAYS" }
        return label to s
    }

    /** Trend score -4..+4 for one timeframe (used by the home-screen widget). */
    fun tfScore(ticker: String, interval: String, range: String): Int = trend(chart(ticker, interval, range).c).second

    fun analyse(s: Sym, price: Double): Analysis {
        val d1 = chart(s.ticker, "1d", "1y")
        val h1 = chart(s.ticker, "60m", "1mo")
        val (td, sd) = trend(d1.c)
        val (th, sh) = trend(h1.c)
        // swing support/resistance from H1
        val k = 3
        val highs = ArrayList<Double>(); val lows = ArrayList<Double>()
        val n = h1.c.size
        for (i in max(k, n - 300) until n - k) {
            var isH = true; var isL = true
            for (j in i - k..i + k) {
                if (h1.h[j] > h1.h[i]) isH = false
                if (h1.l[j] < h1.l[i]) isL = false
            }
            if (isH) highs += h1.h[i]
            if (isL) lows += h1.l[i]
        }
        val res = highs.filter { it > price }.minOrNull()
        val sup = lows.filter { it < price }.maxOrNull()
        // pivots from yesterday
        val pv = if (d1.c.size >= 2) {
            val y = d1.c.size - 2
            val p = (d1.h[y] + d1.l[y] + d1.c[y]) / 3
            linkedMapOf("P" to p, "R1" to 2 * p - d1.l[y], "R2" to p + (d1.h[y] - d1.l[y]),
                "S1" to 2 * p - d1.h[y], "S2" to p - (d1.h[y] - d1.l[y]))
        } else emptyMap()
        // volatility ranges (~68% probability)
        val rets = (1 until d1.c.size).map { ln(d1.c[it] / d1.c[it - 1]) }.takeLast(20)
        val mean = rets.average()
        val sdv = if (rets.size > 5) sqrt(rets.sumOf { (it - mean) * (it - mean) } / (rets.size - 1)) else 0.01
        // short timeframes (for clearer entries): 15 min and 5 min candles of the last few days
        val t15 = try { trend(chart(s.ticker, "15m", "5d").c).first } catch (_: Exception) { "n/a" }
        val t5 = try { trend(chart(s.ticker, "5m", "2d").c).first } catch (_: Exception) { "n/a" }
        return Analysis(td, th, sd, sh, rsi(h1.c), atr(d1), sup, res,
            price * exp(-sdv), price * exp(sdv), price * exp(-sdv * sqrt(5.0)), price * exp(sdv * sqrt(5.0)), pv, t15, t5)
    }

    // ------------------------------------------------------------- news
    /** Health of each news website, so you can see which ones give good, fresh information. */
    data class SourceStat(val name: String, val url: String, val ok: Int = 0, val fail: Int = 0, val items: Int = 0,
                          val newestMin: Long = -1, val lastError: String = "") {
        val score: Int get() {
            val rate = if (ok + fail == 0) 0.0 else ok.toDouble() / (ok + fail)
            val fresh = if (newestMin < 0) 0 else max(0, 30 - (newestMin / 10).toInt())
            return (rate * 50).toInt() + min(items, 40) / 2 + fresh
        }
    }

    // saved copies of the last good download, so a broken website never leaves you with nothing
    var cacheDir: java.io.File? = null
    private val xmlCache = ConcurrentHashMap<String, Pair<Long, String>>()
    private const val FRESH_MS = 120_000L            // do not download the same feed again within 2 minutes
    private const val KEEP_MS = 12 * 3600_000L       // keep a saved copy for 12 hours

    fun initCache(ctx: android.content.Context) {
        if (cacheDir == null) cacheDir = java.io.File(ctx.filesDir, "store/feedcache").apply { mkdirs() }
    }

    private fun cacheFile(key: String): java.io.File? =
        cacheDir?.let { java.io.File(it, "f" + Integer.toHexString(key.hashCode()) + ".txt") }

    /** text, usedSavedCopy, errorText */
    private fun loadFeedText(url: String): Triple<String, Boolean, String> {
        val now = System.currentTimeMillis()
        xmlCache[url]?.let { if (now - it.first < FRESH_MS) return Triple(it.second, false, "") }
        try {
            val body = get(url)
            xmlCache[url] = now to body
            try { cacheFile(url)?.writeText(body) } catch (_: Exception) { }
            return Triple(body, false, "")
        } catch (e: Exception) {
            val err = e.message ?: "error"
            xmlCache[url]?.let { if (now - it.first < KEEP_MS) return Triple(it.second, true, err) }
            try {
                val f = cacheFile(url)
                if (f != null && f.exists() && now - f.lastModified() < KEEP_MS) return Triple(f.readText(), true, err)
            } catch (_: Exception) { }
            throw e
        }
    }

    fun news(feeds: List<Pair<String, String>>, stats: MutableMap<String, SourceStat>): List<Headline> {
        val out = ArrayList<Headline>()
        val now = System.currentTimeMillis()
        for ((name, url) in feeds) {
            val old = stats[url] ?: SourceStat(name, url)
            var items: List<Headline>? = null
            var saved = false
            var err = ""
            for (u in listOf(url) + (BACKUPS[name] ?: emptyList())) {
                try {
                    val (txt, fromSaved, e) = loadFeedText(u)
                    val list = parseFeedSafe(name, txt)
                    if (list.isEmpty()) throw RuntimeException("no items")
                    val newest0 = list.maxOf { it.time }
                    if (!fromSaved && now - newest0 > 72 * 3600_000L)
                        throw RuntimeException("old feed - newest item is ${(now - newest0) / 86_400_000L} days old")
                    items = list; saved = fromSaved; err = e
                    break
                } catch (ex: Exception) {
                    if (err.isEmpty() || u == url) err = ex.message ?: "error"
                }
            }
            if (items != null) {
                out += items
                val newest = items.maxOf { it.time }
                stats[url] = old.copy(name = name, ok = old.ok + (if (saved) 0 else 1), fail = old.fail + (if (saved) 1 else 0),
                    items = items.size, newestMin = (now - newest) / 60_000,
                    lastError = if (saved) "showing saved copy ($err)" else "")
            } else {
                stats[url] = old.copy(name = name, fail = old.fail + 1, lastError = err)
            }
        }
        val cutoff = now - 36 * 3600_000L
        return out.filter { it.time > cutoff }.distinctBy { it.title }.sortedByDescending { it.time }
    }

    /** Reads a feed even when the website sends slightly broken XML (raw "&", bad characters, HTML entities). */
    private fun parseFeedSafe(source: String, xml0: String): List<Headline> {
        val xml = xml0.trimStart('\uFEFF', ' ', '\n', '\r', '\t')
        for (x in listOf(xml, sanitizeXml(xml))) {
            try { val r = parseFeed(source, x); if (r.isNotEmpty()) return r } catch (_: Exception) { }
        }
        return parseLoose(source, xml)
    }

    private fun sanitizeXml(s: String): String {
        var t = s.replace(Regex("[\\x00-\\x08\\x0B\\x0C\\x0E-\\x1F]"), "")
        t = t.replace(Regex("&(?!(?:amp|lt|gt|quot|apos|#[0-9]+|#x[0-9a-fA-F]+);)"), "&amp;")
        return t
    }

    private fun cleanTitle(t0: String): String {
        var t = t0.replace("<![CDATA[", "").replace("]]>", "")
        if (t.contains('&') || t.contains('<')) {
            t = try { android.text.Html.fromHtml(t.replace("&amp;nbsp;", " "), android.text.Html.FROM_HTML_MODE_LEGACY).toString() } catch (_: Exception) { t }
        }
        return t.replace(Regex("\\s+"), " ").trim()
    }

    /** Last-resort reader: pulls title / link / date out with simple text matching. */
    private fun parseLoose(source: String, xml: String): List<Headline> {
        val out = ArrayList<Headline>()
        val itemRe = Regex("<(item|entry)[ >].*?</\\1>", RegexOption.DOT_MATCHES_ALL)
        for (m in itemRe.findAll(xml)) {
            val b = m.value
            fun tag(vararg names: String): String {
                for (n in names) {
                    val r = Regex("<" + n + "[^>]*>(.*?)</" + n + ">", RegexOption.DOT_MATCHES_ALL).find(b)
                    if (r != null) return r.groupValues[1].replace("<![CDATA[", "").replace("]]>", "").trim()
                }
                return ""
            }
            val title = cleanTitle(tag("title"))
            if (title.isBlank()) continue
            var link = tag("link")
            if (link.isBlank()) link = Regex("<link[^>]*href=\"([^\"]+)\"").find(b)?.groupValues?.get(1) ?: ""
            out += Headline(source, title, link, parseDate(tag("pubDate", "published", "updated", "dc:date")))
        }
        return out
    }

    private fun parseFeed(source: String, xml: String): List<Headline> {
        val p = Xml.newPullParser()
        p.setFeature(XmlPullParser.FEATURE_PROCESS_NAMESPACES, false)
        p.setInput(StringReader(xml))
        val out = ArrayList<Headline>()
        var inItem = false; var title = ""; var link = ""; var date = ""; var tag = ""
        while (p.next() != XmlPullParser.END_DOCUMENT) {
            when (p.eventType) {
                XmlPullParser.START_TAG -> {
                    tag = p.name
                    if (tag == "item" || tag == "entry") { inItem = true; title = ""; link = ""; date = "" }
                    if (inItem && tag == "link" && p.getAttributeValue(null, "href") != null) link = p.getAttributeValue(null, "href")
                }
                XmlPullParser.TEXT -> if (inItem) when (tag) {
                    "title" -> title += p.text
                    "link" -> if (link.isEmpty()) link = p.text.trim()
                    "pubDate", "published", "updated", "dc:date" -> if (date.isEmpty()) date = p.text.trim()
                }
                XmlPullParser.END_TAG -> {
                    if ((p.name == "item" || p.name == "entry") && inItem) {
                        inItem = false
                        if (title.isNotBlank()) out += Headline(source, cleanTitle(title), link, parseDate(date))
                    }
                    tag = ""
                }
            }
        }
        return out
    }

    private val DATE_PATTERNS = listOf("EEE, d MMM yyyy HH:mm:ss Z", "EEE, d MMM yyyy HH:mm:ss zzz", "d MMM yyyy HH:mm:ss Z",
        "yyyy-MM-dd'T'HH:mm:ss.SSSXXX", "yyyy-MM-dd'T'HH:mm:ssXXX", "yyyy-MM-dd'T'HH:mm:ss", "yyyy-MM-dd HH:mm:ss")

    private fun parseDate(s0: String): Long {
        val s = s0.trim()
        if (s.isBlank()) return System.currentTimeMillis()
        try { return ZonedDateTime.parse(s, DateTimeFormatter.RFC_1123_DATE_TIME).toInstant().toEpochMilli() } catch (_: Exception) { }
        try { return OffsetDateTime.parse(s).toInstant().toEpochMilli() } catch (_: Exception) { }
        try { return Instant.parse(s).toEpochMilli() } catch (_: Exception) { }
        for (pat in DATE_PATTERNS) {
            try {
                val f = java.text.SimpleDateFormat(pat, Locale.ENGLISH)
                f.timeZone = java.util.TimeZone.getTimeZone("UTC")
                return f.parse(s)!!.time
            } catch (_: Exception) { }
        }
        return System.currentTimeMillis()
    }

    fun headlinesFor(all: List<Headline>, s: Sym) = all.filter { h -> s.kw.any { h.title.lowercase(Locale.ROOT).contains(it) } }

    // ------------------------------------------------------------- calendar
    private const val CALENDAR_NEXT = "https://nfs.faireconomy.media/ff_calendar_nextweek.json"
    private var calCache: Pair<Long, List<Event>>? = null

    private fun parseCalendar(body: String): List<Event> {
        val a = JSONArray(body)
        return (0 until a.length()).mapNotNull {
            val e = a.getJSONObject(it)
            try {
                Event(e.getString("title"), e.getString("country"),
                    OffsetDateTime.parse(e.getString("date")).toInstant().toEpochMilli(),
                    e.optString("impact"), e.optString("forecast"), e.optString("previous"))
            } catch (_: Exception) { null }
        }
    }

    /** This week + next week from Forex Factory's feed. Reuses a saved copy when the website is down. */
    fun calendar(): List<Event> {
        val now = System.currentTimeMillis()
        calCache?.let { if (now - it.first < 300_000L) return it.second }
        val all = ArrayList<Event>()
        var err: Exception? = null
        val file = cacheDir?.let { java.io.File(it, "calendar_week.txt") }
        try {
            val body = get(CALENDAR)
            all += parseCalendar(body)
            try { file?.writeText(body) } catch (_: Exception) { }
        } catch (e: Exception) { err = e }
        try { all += parseCalendar(get(CALENDAR_NEXT)) } catch (_: Exception) { }      // only exists late in the week
        if (all.isEmpty()) {
            calCache?.let { if (now - it.first < KEEP_MS) return it.second }
            try {
                if (file != null && file.exists() && now - file.lastModified() < KEEP_MS) all += parseCalendar(file.readText())
            } catch (_: Exception) { }
        }
        if (all.isEmpty()) throw err ?: RuntimeException("calendar unavailable")
        val res = all.distinctBy { it.title + "|" + it.country + "|" + it.time }.sortedBy { it.time }
        calCache = now to res
        return res
    }

    // ------------------------------------------------------------- news sentiment + outlook
    private val UP = listOf("rise", "rises", "rising", "gain", "gains", "jump", "jumps", "surge", "rally", "rallies", "climb",
        "climbs", "higher", "record high", "soar", "rebound", "strong", "bullish", "advance", "up ")
    private val DOWN = listOf("fall", "falls", "falling", "drop", "drops", "slide", "slides", "slump", "plunge", "decline",
        "declines", "lower", "weak", "bearish", "tumble", "retreat", "sink", "down ")

    private fun dir(t: String) = UP.count { t.contains(it) } - DOWN.count { t.contains(it) }

    /** +1 headline is good for the symbol's price, -1 bad, 0 neutral. EUR/USD falls when the dollar rises. */
    fun headlineScore(s: Sym, title: String): Int {
        val t = " " + title.lowercase(Locale.ROOT) + " "
        val d = dir(t).coerceIn(-1, 1)
        if (d == 0) return 0
        return when (s.key) {
            "EURUSD" -> when {
                listOf("euro", "eur/usd", "eurusd", "ecb").any { t.contains(it) } -> d
                listOf("dollar", "usd", "greenback", "treasury yield", "yields").any { t.contains(it) } -> -d
                else -> 0
            }
            "GOLD" -> when {
                listOf("gold", "xau", "bullion").any { t.contains(it) } -> d
                listOf("dollar", "yields").any { t.contains(it) } -> -d
                else -> 0
            }
            else -> if (s.kw.take(3).any { t.contains(it) }) d else 0
        }
    }

    data class Outlook(val direction: String, val confidence: Int, val score: Int, val newsScore: Int,
                       val target1: Double, val target2: Double, val invalidation: Double)

    /**
     * Rule-based outlook for the next 24 h: trend (D1 weighted x2 + H1) + RSI extremes + headline sentiment.
     * Confidence is capped at 80% - markets are never certain.
     */
    fun outlook(s: Sym, price: Double, a: Analysis, heads: List<Headline>): Outlook {
        val news = headlinesFor(heads, s).take(20).sumOf { headlineScore(s, it.title) }.coerceIn(-3, 3)
        var score = a.scoreD1 * 2 + a.scoreH1 + news
        if (a.rsi > 75) score -= 2 else if (a.rsi < 25) score += 2
        val direction = when { score >= 3 -> "UP"; score <= -3 -> "DOWN"; else -> "RANGE" }
        val conf = min(80, 50 + abs(score) * 4)
        val up1 = a.resistance ?: (price + a.atr * 0.5)
        val dn1 = a.support ?: (price - a.atr * 0.5)
        return when (direction) {
            "UP" -> Outlook(direction, conf, score, news, up1, up1 + a.atr * 0.5, dn1)
            "DOWN" -> Outlook(direction, conf, score, news, dn1, dn1 - a.atr * 0.5, up1)
            else -> Outlook(direction, conf, score, news, up1, dn1, price)
        }
    }

    // ------------------------------------------------------------- formatting
    fun fmt(v: Double?, digits: Int) = if (v == null || v.isNaN()) "-" else "%.${digits}f".format(Locale.ROOT, v)
    fun dubai(ms: Long): String = DateTimeFormatter.ofPattern("EEE HH:mm", Locale.ENGLISH).format(Instant.ofEpochMilli(ms).atZone(DUBAI))

    /** Compact text snapshot that is given to the AI when you ask about markets. */
    fun snapshot(quotes: Map<String, Quote>, an: Map<String, Analysis>, events: List<Event>, heads: List<Headline>,
                 outs: Map<String, Outlook> = emptyMap(), accuracy: Map<String, String> = emptyMap()): String {
        val sb = StringBuilder()
        val now = System.currentTimeMillis()
        sb.append("LIVE MARKET DATA (Dubai time ${dubai(now)}):\n")
        for (s in SYMBOLS) {
            val q = quotes[s.key] ?: continue
            val a = an[s.key]
            sb.append("- ${s.name}: ${fmt(q.price, s.digits)} (${"%+.2f".format(Locale.ROOT, q.changePct)}% today)")
            if (a != null) {
                sb.append("; bias ${a.bias}; D1 ${a.trendD1}, H1 ${a.trendH1}, M15 ${a.trendM15}, M5 ${a.trendM5}, RSI(H1) ${"%.0f".format(a.rsi)}; ")
                sb.append("support ${fmt(a.support, s.digits)}, resistance ${fmt(a.resistance, s.digits)}; ")
                sb.append("likely today ${fmt(a.dayLow, s.digits)}-${fmt(a.dayHigh, s.digits)}, ")
                sb.append("this week ${fmt(a.weekLow, s.digits)}-${fmt(a.weekHigh, s.digits)}; daily ATR ${fmt(a.atr, s.digits)}")
            }
            val o = outs[s.key]
            if (o != null) {
                sb.append("; SYSTEM OUTLOOK 24h: ${o.direction} (${o.confidence}%), news sentiment ${o.newsScore}, ")
                sb.append("targets ${fmt(o.target1, s.digits)} / ${fmt(o.target2, s.digits)}, invalidation ${fmt(o.invalidation, s.digits)}")
                accuracy[s.key]?.let { sb.append("; past outlook accuracy $it") }
            }
            sb.append("\n")
        }
        val next = events.filter { it.impact == "High" && it.time > now - 3600_000 && it.time < now + 36 * 3600_000 }.take(8)
        if (next.isNotEmpty()) {
            sb.append("High-impact events:\n")
            next.forEach { sb.append("- ${dubai(it.time)} ${it.country} ${it.title} (forecast ${it.forecast.ifBlank { "-" }}, previous ${it.previous.ifBlank { "-" }})\n") }
        }
        if (heads.isNotEmpty()) {
            sb.append("Latest headlines:\n")
            heads.take(10).forEach { sb.append("- ${dubai(it.time)} [${it.source}] ${it.title}\n") }
        }
        return sb.toString()
    }

    fun minMax(v: List<Double>) = (v.minOrNull() ?: 0.0) to (v.maxOrNull() ?: 0.0)
    fun clampPct(x: Double) = min(1.0, max(0.0, x))
}
