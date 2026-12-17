package com.rehan.superai

import org.json.JSONObject
import org.jsoup.Jsoup
import java.net.URLDecoder
import java.net.URLEncoder
import java.util.Locale

/**
 * Internet look-up for questions the on-phone AI can't answer from its own knowledge.
 * Search: DuckDuckGo (no account / key) with Wikipedia as backup. Then the top pages are read and their
 * text is given to the AI so it can answer with sources.
 */
object Web {
    data class Result(val title: String, val url: String, val snippet: String, var text: String = "")

    private const val UA = "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128 Mobile Safari/537.36"

    /** Questions that clearly need fresh information -> search before answering. */
    private val FRESH = listOf(
        "latest", "today", "tonight", "yesterday", "tomorrow", "this week", "news", "current", "currently", "right now",
        "now ", "price", "rate", "weather", "score", "who won", "who is the", "president", "prime minister", "ceo",
        "2025", "2026", "2027", "recent", "update", "release", "launched", "new version", "schedule", "open now",
        "aaj", "abhi", "khabar", "taza", "آج", "ابھی", "خبر", "تازہ", "قیمت",
    )

    fun needsFreshInfo(q: String): Boolean {
        val t = " " + q.lowercase(Locale.ROOT) + " "
        return FRESH.any { t.contains(it) }
    }

    /** Answer says it doesn't know -> look it up on the internet. */
    private val UNSURE = Regex(
        "(?i)(i don.?t know|i do not know|not sure|no information|don.?t have (any )?(information|data|access)|" +
            "cannot (browse|access)|can.?t (browse|access)|unable to (browse|access|find)|my knowledge|knowledge cut|" +
            "as of my|real.?time|not able to provide|i am not aware|i'm not aware|مجھے معلوم نہیں|معلومات نہیں)"
    )

    fun soundsUnsure(answer: String) = answer.length < 1500 && UNSURE.containsMatchIn(answer)

    // ------------------------------------------------------------- search
    fun search(query: String, max: Int = 5): List<Result> {
        val out = ArrayList<Result>()
        try { out += duckDuckGo(query, max) } catch (_: Exception) { }
        if (out.size < 2) try { out += wikipedia(query, 3) } catch (_: Exception) { }
        return out.distinctBy { it.url }.take(max)
    }

    private fun duckDuckGo(q: String, max: Int): List<Result> {
        val doc = Jsoup.connect("https://html.duckduckgo.com/html/").data("q", q).userAgent(UA)
            .timeout(15000).post()
        return doc.select("div.result").filter { !it.hasClass("result--ad") }.mapNotNull { r ->
            val a = r.selectFirst("a.result__a") ?: return@mapNotNull null
            var href = a.attr("href")
            if (href.contains("uddg=")) href = URLDecoder.decode(href.substringAfter("uddg=").substringBefore("&"), "UTF-8")
            if (href.startsWith("//")) href = "https:$href"
            if (!href.startsWith("http") || href.contains("duckduckgo.com/y.js")) return@mapNotNull null
            Result(a.text(), href, r.selectFirst(".result__snippet")?.text() ?: "")
        }.take(max)
    }

    private fun wikipedia(q: String, max: Int): List<Result> {
        val url = "https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=$max&srsearch=" +
            URLEncoder.encode(q, "UTF-8")
        val body = Jsoup.connect(url).userAgent(UA).ignoreContentType(true).timeout(15000).execute().body()
        val arr = JSONObject(body).getJSONObject("query").getJSONArray("search")
        return (0 until arr.length()).map {
            val o = arr.getJSONObject(it)
            val title = o.getString("title")
            Result(title, "https://en.wikipedia.org/wiki/" + URLEncoder.encode(title.replace(' ', '_'), "UTF-8"),
                Jsoup.parse(o.optString("snippet")).text())
        }
    }

    /** Main readable text of a web page. */
    fun pageText(url: String, maxChars: Int): String {
        val doc = Jsoup.connect(url).userAgent(UA).timeout(15000).followRedirects(true).get()
        doc.select("script, style, nav, header, footer, aside, form, noscript, svg, iframe").remove()
        val main = doc.selectFirst("article") ?: doc.selectFirst("main") ?: doc.body()
        val text = main.select("p, h1, h2, h3, li, td").joinToString("\n") { it.text() }.ifBlank { main.text() }
        return text.replace(Regex("\n{2,}"), "\n").take(maxChars)
    }

    /** Search + read the top pages. Returns the results with page text filled in. */
    fun research(query: String, pages: Int = 3, perPage: Int = 1500): List<Result> {
        val res = search(query, 5)
        res.take(pages).forEach { r ->
            r.text = try { pageText(r.url, perPage) } catch (_: Exception) { "" }
            if (r.text.isBlank()) r.text = r.snippet
        }
        res.drop(pages).forEach { it.text = it.snippet }
        return res
    }

    /** Text block given to the AI. */
    fun context(results: List<Result>): String = buildString {
        append("WEB SEARCH RESULTS (fetched just now from the internet):\n")
        results.forEachIndexed { i, r ->
            append("[${i + 1}] ${r.title} — ${r.url}\n${r.text.take(1600)}\n\n")
        }
    }

    fun sourcesLine(results: List<Result>): String =
        "\n\n🌐 Sources:\n" + results.mapIndexed { i, r -> "[${i + 1}] ${r.url}" }.joinToString("\n")
}
