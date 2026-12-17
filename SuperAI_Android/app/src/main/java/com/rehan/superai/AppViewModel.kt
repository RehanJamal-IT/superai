package com.rehan.superai

import android.app.Application
import android.net.Uri
import android.provider.OpenableColumns
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val ctx = app.applicationContext
    val store = Store(ctx)

    val messages = mutableStateListOf<ChatMsg>().apply { addAll(store.loadChat()) }
    val notes = mutableStateListOf<String>().apply { addAll(store.loadNotes()) }
    val progress = mutableStateMapOf<String, String>().apply { putAll(store.loadProgress()) }

    var status by mutableStateOf("")
    var busy by mutableStateOf(false)          // loading or answering
    var answering by mutableStateOf(false)
    var importProgress by mutableStateOf(-1f)  // -1 = not importing
    var tab by mutableStateOf(0)
    var useGpu by mutableStateOf(store.useGpu)

    private var job: Job? = null

    // ------------------------------------------------------------------ markets (internet)
    val quotes = mutableStateMapOf<String, Quote>()
    val analyses = mutableStateMapOf<String, Analysis>()
    val headlines = mutableStateListOf<Headline>()
    val events = mutableStateListOf<Event>()
    var marketStatus by mutableStateOf("")
    private var marketJob: Job? = null
    val feeds = mutableStateListOf<Pair<String, String>>().apply { addAll(store.loadFeeds()) }
    val sourceStats = mutableStateMapOf<String, Market.SourceStat>()
    val outlooks = mutableStateMapOf<String, Market.Outlook>()
    private val predictions = store.loadPredictions().toMutableList()
    val accuracy = mutableStateMapOf<String, String>()

    fun addFeed(name: String, url: String) {
        if (url.isBlank() || feeds.any { it.second == url.trim() }) return
        feeds.add(name.trim().ifEmpty { url.trim().removePrefix("https://").substringBefore('/') } to url.trim())
        store.saveFeeds(feeds)
    }

    fun removeFeed(i: Int) {
        if (i in feeds.indices) { feeds.removeAt(i); store.saveFeeds(feeds) }
    }

    // ------------------------------------------------------------------ trade plans + price alerts (same as laptop)
    val plans = mutableStateMapOf<String, Plan>()
    val alerts = mutableStateListOf<PriceAlert>().apply { addAll(store.loadAlerts()) }
    var balance by mutableStateOf(store.balance)
    var riskPct by mutableStateOf(store.riskPct)
    var notifyPlans by mutableStateOf(store.notifyPlans)
    var notifyNews by mutableStateOf(store.notifyNews)
    private var lastWatch = 0L

    fun changeBalance(v: Double) { balance = v; store.balance = v; refreshPlans() }
    fun changeRisk(v: Double) { riskPct = v; store.riskPct = v; refreshPlans() }
    fun changeNotifyPlans(v: Boolean) { notifyPlans = v; store.notifyPlans = v }
    fun changeNotifyNews(v: Boolean) { notifyNews = v; store.notifyNews = v }

    fun addAlert(key: String, level: Double, note: String) {
        val price = quotes[key]?.price ?: return
        val a = PriceAlert(System.currentTimeMillis(), key, if (level > price) "above" else "below", level, note,
            System.currentTimeMillis())
        alerts.add(0, a)
        store.saveAlerts(alerts)
        val s = Market.SYMBOLS.firstOrNull { it.key == key }
        logTask("🔔 Alert set", "${s?.name ?: key} ${a.cond} ${s?.let { Market.fmt(level, it.digits) } ?: level}",
            if (note.isNotBlank()) note else "")
        scheduleBackup()
    }

    fun deleteAlert(id: Long) {
        alerts.removeAll { it.id == id }
        store.saveAlerts(alerts)
    }

    /** Recalculate the trade plans (entry / stop-loss / take-profit / lot size) for all symbols. */
    fun refreshPlans() {
        viewModelScope.launch {
            val ev = events.toList()
            for (s in Market.SYMBOLS) {
                val q = quotes[s.key] ?: continue
                val a = analyses[s.key] ?: continue
                val o = outlooks[s.key] ?: continue
                try {
                    val p = withContext(Dispatchers.IO) { Pro.plan(s, q.price, a, o, ev, balance, riskPct) }
                    plans[s.key] = p
                } catch (_: Exception) { }
            }
        }
    }

    private fun watchInApp() {
        if (System.currentTimeMillis() - lastWatch < 30_000) return
        lastWatch = System.currentTimeMillis()
        val q = quotes.toMap()
        val ev = events.toList()
        viewModelScope.launch {
            val msgs = withContext(Dispatchers.IO) {
                try { Watch.check(ctx, store, plans = false, quotes = q, events = ev) } catch (_: Exception) { emptyList() }
            }
            if (msgs.isNotEmpty()) {
                alerts.clear(); alerts.addAll(store.loadAlerts())
                marketStatus = "🔔 " + msgs.first()
            }
            // READY plans while the app is open
            if (notifyPlans) for ((k, p) in plans) {
                if (p.verdict == "READY" && p.setups.isNotEmpty() && !store.wasNotified("ready|$k", 4 * 3600_000L)) {
                    store.markNotified("ready|$k")
                    val x = p.setups[0]
                    Notify.show(ctx, "🧭 ${p.sym.name} trade plan READY",
                        "${x.order} at ${Market.fmt(x.entry, p.sym.digits)}, stop-loss ${Market.fmt(x.sl, p.sym.digits)}, " +
                            "TP1 ${Market.fmt(x.tp1, p.sym.digits)}. Check before you trade.", 9000 + Market.SYMBOLS.indexOf(p.sym))
                }
            }
        }
    }

    fun resetFeeds() { feeds.clear(); feeds.addAll(Market.DEFAULT_FEEDS); store.saveFeeds(feeds) }

    /** Save a 24h outlook (max one per symbol every 6 h) and grade old ones against the real price. */
    private fun trackOutlook(key: String, price: Double, o: Market.Outlook) {
        val now = System.currentTimeMillis()
        // grade predictions older than 24 h
        for (i in predictions.indices) {
            val p = predictions[i]
            if (p.sym != key || p.result.isNotEmpty() || now - p.time < 24 * 3600_000L) continue
            val move = (price - p.price) / p.price * 100
            val res = when (p.dir) {
                "UP" -> if (move > 0.05) "HIT" else "MISS"
                "DOWN" -> if (move < -0.05) "HIT" else "MISS"
                else -> if (kotlin.math.abs(move) < 0.5) "HIT" else "MISS"
            }
            predictions[i] = p.copy(result = res)
        }
        val last = predictions.lastOrNull { it.sym == key }
        if (last == null || now - last.time > 6 * 3600_000L) predictions.add(Store.Prediction(key, o.direction, price, now, o.confidence))
        store.savePredictions(predictions)
        val graded = predictions.filter { it.sym == key && it.result.isNotEmpty() }
        accuracy[key] = if (graded.isEmpty()) "measuring (first result after 24 h)"
            else "${graded.count { it.result == "HIT" }}/${graded.size} correct"
    }

    /** Live loop while the Markets screen is open: prices every 5 s, analysis 1 min, news 5 min, calendar 30 min. */
    fun startMarkets() {
        if (marketJob?.isActive == true) return
        marketJob = viewModelScope.launch {
            var lastAnalysis = 0L; var lastNews = 0L; var lastCal = 0L
            val lastFull = HashMap<String, Long>()
            while (true) {
                val now = System.currentTimeMillis()
                var errors = 0
                withContext(Dispatchers.IO) {
                    // symbols on screen: price every second (tiny request); full chart every 15 s, others every 30 s
                    val vis = liveKeys
                    for (s in Market.SYMBOLS) {
                        val old = quotes[s.key]
                        val fullDue = now - (lastFull[s.key] ?: 0L) > (if (s.key in vis) 15_000L else 30_000L)
                        try {
                            if (old == null || fullDue) {
                                val q = Market.quote(s)
                                lastFull[s.key] = now
                                withContext(Dispatchers.Main) { quotes[s.key] = q }
                            } else if (s.key in vis) {
                                val p = Market.livePrice(s)
                                val prev = old.price / (1 + old.changePct / 100)
                                val q = old.copy(price = p, changePct = (p / prev - 1) * 100, time = System.currentTimeMillis(),
                                    spark = if (old.spark.isEmpty()) old.spark else old.spark.dropLast(1) + p)
                                withContext(Dispatchers.Main) { quotes[s.key] = q }
                            }
                        } catch (_: Exception) { errors++ }
                    }
                    if (now - lastAnalysis > 60_000) {
                        lastAnalysis = now
                        for (s in Market.SYMBOLS) {
                            val p = quotes[s.key]?.price ?: continue
                            try { val a = Market.analyse(s, p); withContext(Dispatchers.Main) { analyses[s.key] = a } }
                            catch (_: Exception) { }
                        }
                    }
                    if (now - lastNews > 300_000) {
                        lastNews = now
                        try {
                            val stats = HashMap(sourceStats)
                            val n = Market.news(feeds.toList(), stats)
                            withContext(Dispatchers.Main) { headlines.clear(); headlines.addAll(n.take(120)); sourceStats.putAll(stats) }
                        }
                        catch (_: Exception) { }
                    }
                    if (now - lastCal > 1_800_000) {
                        lastCal = now
                        try { val c = Market.calendar(); withContext(Dispatchers.Main) { events.clear(); events.addAll(c) } }
                        catch (_: Exception) { }
                    }
                }
                if (now == lastAnalysis) {   // analysis refreshed in this pass -> update outlooks (once)
                    for (s in Market.SYMBOLS) {
                        val q = quotes[s.key] ?: continue
                        val a = analyses[s.key] ?: continue
                        val o = Market.outlook(s, q.price, a, headlines)
                        outlooks[s.key] = o
                        trackOutlook(s.key, q.price, o)
                    }
                    refreshPlans()
                }
                watchInApp()
                marketStatus = if (errors > 0 && (quotes.isEmpty() || errors >= liveKeys.size)) "⚠ No connection - check internet" else
                    "🟢 Live • " + java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.ROOT)
                        .apply { timeZone = java.util.TimeZone.getTimeZone("Asia/Dubai") }.format(java.util.Date()) + " Dubai"
                kotlinx.coroutines.delay(if (errors > 0) 3_000 else 1_000)
            }
        }
    }

    /** Symbols visible on the Markets screen right now (they get the 1-second price ticker). */
    @Volatile var liveKeys: List<String> = listOf("EURUSD", "GOLD")

    fun stopMarkets() { marketJob?.cancel(); marketJob = null }

    fun marketSnapshot(): String =
        if (quotes.isEmpty()) "" else Market.snapshot(quotes, analyses, events,
            Market.SYMBOLS.flatMap { Market.headlinesFor(headlines, it) }.distinct().sortedByDescending { it.time }, outlooks, accuracy) +
            (if (plans.isEmpty()) "" else "\nTRADE PLANS (when + where to buy/sell, rules-based):\n" +
                Market.SYMBOLS.mapNotNull { plans[it.key] }.joinToString("\n\n") { Pro.text(it) })

    fun askMarketAnalysis(symbol: String? = null) {
        tab = 0
        val what = symbol ?: "EUR/USD, gold, silver and wheat"
        send("Give me your full market analysis and prediction for $what using the live data: " +
            "1) current trend and why, 2) what the latest Bloomberg / Forex Factory / other headlines mean for the price, " +
            "3) high-impact events today (Dubai time) and how they could move it, " +
            "4) YOUR PREDICTION for the next 24 hours and this week with a probability %, price targets and the level " +
            "that would prove it wrong, 5) a trade idea (entry zone, stop-loss, take-profit, risk 1%) or 'no trade' if unclear.")
    }

    // ------------------------------------------------------------------ 📰 briefing when the app opens (Briefing.kt)
    var briefOpen by mutableStateOf(false)
    var brief by mutableStateOf<Briefing.Result?>(null)
    var briefBusy by mutableStateOf(false)
    var briefUrdu by mutableStateOf(Briefing.urdu(ctx))
    var briefAutoShow by mutableStateOf(Briefing.autoShow(ctx))
    var briefAutoSpeak by mutableStateOf(Briefing.autoSpeak(ctx))
    var briefAi by mutableStateOf("")
    var briefAiBusy by mutableStateOf(false)
    private var briefJob: Job? = null

    fun changeBriefUrdu(v: Boolean) { briefUrdu = v; Briefing.setUrdu(ctx, v); Speech.stop() }
    fun changeBriefAutoShow(v: Boolean) { briefAutoShow = v; Briefing.setAutoShow(ctx, v) }
    fun changeBriefAutoSpeak(v: Boolean) { briefAutoSpeak = v; Briefing.setAutoSpeak(ctx, v); if (!v) Speech.stop() }

    /** Called from MainActivity.onStart: every time SuperAI comes to the screen. */
    fun onAppStart() {
        if (Briefing.shouldAutoShow(ctx, System.currentTimeMillis())) openBriefing(auto = true)
    }

    fun closeBriefing() {
        briefOpen = false
        if (brief != null && Speech.current == brief?.time) Speech.stop()
    }

    fun openBriefing(auto: Boolean = false, force: Boolean = false) {
        briefOpen = true
        if (briefJob?.isActive == true) return
        if (force) Speech.stop()
        briefBusy = true
        briefAi = ""
        val lastVisit = Briefing.lastVisit(ctx)
        val lastPrices = Briefing.lastPrices(ctx)
        fun make(loading: Boolean) = Briefing.build(System.currentTimeMillis(), store.userName, quotes.toMap(), analyses.toMap(),
            events.toList(), headlines.toList(), lastVisit, lastPrices, loading)
        briefJob = viewModelScope.launch {
            try {
                // 1) prices + economic calendar (fast) -> show at once
                withContext(Dispatchers.IO) {
                    for (s in Market.SYMBOLS) {
                        try { val q = Market.quote(s); withContext(Dispatchers.Main) { quotes[s.key] = q } } catch (_: Exception) { }
                    }
                    try { val c = Market.calendar(); withContext(Dispatchers.Main) { events.clear(); events.addAll(c) } } catch (_: Exception) { }
                }
                brief = make(loading = true)
                // 2) headlines from all news websites at the same time (slower)
                val stats = HashMap<String, Market.SourceStat>()
                val heads = withContext(Dispatchers.IO) {
                    kotlinx.coroutines.coroutineScope {
                        feeds.toList().map { f ->
                            async {
                                val st = HashMap<String, Market.SourceStat>()
                                sourceStats[f.second]?.let { st[f.second] = it }
                                val n = try { Market.news(listOf(f), st) } catch (_: Exception) { emptyList() }
                                synchronized(stats) { stats.putAll(st) }
                                n
                            }
                        }.awaitAll().flatten()
                    }
                }.distinctBy { it.title }.sortedByDescending { it.time }
                if (heads.isNotEmpty()) { headlines.clear(); headlines.addAll(heads.take(120)) }
                sourceStats.putAll(stats)
                val r = make(loading = false)
                brief = r
                Briefing.markShown(ctx, System.currentTimeMillis(), quotes.toMap())
                if (auto && briefAutoSpeak && briefOpen) speakBrief()
            } catch (e: Throwable) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                if (brief == null) brief = make(loading = false)
            } finally {
                briefBusy = false
            }
        }
    }

    fun speakBrief() {
        val r = brief ?: return
        val text = if (briefUrdu) Briefing.speech(r.ur) + (if (briefAi.isNotBlank()) "\nخبروں کا ترجمہ۔\n$briefAi" else "")
                   else Briefing.speech(r.en)
        try { Speech.play(ctx, r.time, text) } catch (_: Exception) { }
    }

    /** The phone's AI translates the briefing headlines into Urdu (the chat is left untouched). */
    fun translateBriefHeadlines() {
        val r = brief ?: return
        if (briefAiBusy || r.heads.isEmpty()) return
        if (!AiEngine.isLoaded) {
            status = if (hasModel()) "Brain is still loading…" else "Import an AI model first (Settings)."
            return
        }
        if (busy) { status = "Wait until the current answer is finished."; return }
        briefAiBusy = true
        briefAi = ""
        viewModelScope.launch {
            var acc = ""
            try {
                val prompt = Briefing.translatePrompt(r.heads)
                AiEngine.ensureRoom(systemPrompt(), messages, prompt)
                AiEngine.ask(prompt).collect { piece ->
                    acc = if (piece.startsWith(acc) && acc.isNotEmpty()) piece else acc + piece
                    briefAi = acc
                }
                AiEngine.noteAnswer(acc)
            } catch (e: Throwable) {
                if (acc.isEmpty()) acc = "⚠ ${e.message ?: "translation failed"}"
            } finally {
                try { AiEngine.newConversation(systemPrompt(), messages) } catch (_: Throwable) {}  // restore the chat
                briefAi = acc.trim()
                briefAiBusy = false
                if (briefUrdu && briefAi.isNotBlank() && !briefAi.startsWith("⚠") && briefOpen) {
                    try { Speech.stop(); Speech.play(ctx, r.time, briefAi) } catch (_: Exception) { }
                }
            }
        }
    }

    // ------------------------------------------------------------------ AI advice for a ticket (fills the ticket, not the chat)
    var adviceBusy by mutableStateOf(false)
        private set

    /** Ask the phone's local AI for the likely cause + fix of a ticket. Result goes to onText; the chat is left untouched. */
    fun adviseTicket(t: LTicket, onText: (String) -> Unit) {
        if (adviceBusy) return
        if (!AiEngine.isLoaded) {
            status = if (hasModel()) "Brain is still loading…" else "Import an AI model first (Settings)."
            return
        }
        adviceBusy = true
        viewModelScope.launch {
            var acc = ""
            try {
                val prompt = buildString {
                    append("You are an IT support engineer. A user reported the ticket below. ")
                    append("Give the most likely CAUSE and a short, clear step-by-step FIX the technician should try. ")
                    append("Be practical. Do not ask for the password.\n\n")
                    append("Ticket #").append(t.id).append("\n")
                    append("Subject: ").append(t.subject).append("\n")
                    append("Category: ").append(t.category).append("\n")
                    append("Priority: ").append(t.priority).append("\n")
                    if (t.place.isNotBlank()) append("Location: ").append(t.place).append("\n")
                    if (t.details.isNotBlank()) append("Details: ").append(t.details).append("\n")
                }
                AiEngine.ensureRoom(systemPrompt(), messages, prompt)
                AiEngine.ask(prompt).collect { acc += it }
                AiEngine.noteAnswer(acc)
            } catch (e: Throwable) {
                if (acc.isEmpty()) acc = "⚠ ${e.message ?: "could not generate advice"}"
            } finally {
                try { AiEngine.newConversation(systemPrompt(), messages) } catch (_: Throwable) {}  // restore the chat
                adviceBusy = false
                onText(acc.trim())
                logTask("🧠 Ticket advice", "#${t.id} ${t.subject}", acc)
            }
        }
    }

    // ------------------------------------------------------------------ laptop SuperAI (tickets, inventory, licences…)
    var laptop by mutableStateOf(Laptop.parse(store.loadLaptop()))
    var laptopStatus by mutableStateOf("")
    private var laptopJob: Job? = null

    /** Download the laptop's latest data from Google Drive (it uploads every 20 min when something changed). */
    fun refreshLaptop(quiet: Boolean = false) {
        if (laptopJob?.isActive == true) return
        laptopJob = viewModelScope.launch {
            val t = validToken() ?: run {
                if (!quiet) laptopStatus = "Connect Google Drive first (Settings) - same Google account as the laptop."
                return@launch
            }
            laptopStatus = "🔄 Getting laptop data from Google Drive…"
            try {
                val json = withContext(Dispatchers.IO) { Drive.downloadNamed(t, "superai_laptop_view.json") }
                if (json == null) {
                    laptopStatus = "No laptop data yet. On the laptop: IT desk > Connections > ☁ Backup now."
                } else {
                    val d = Laptop.parse(json)
                    if (d != null) {
                        store.saveLaptop(json)
                        laptop = d
                        laptopStatus = "✓ Laptop data from " + Market.dubai(d.time)
                        // actions the laptop has done -> remove from the phone queue, show the result
                        val done = actions.filter { d.applied.containsKey(it.optString("id")) }
                        if (done.isNotEmpty()) {
                            val errors = done.mapNotNull { a -> d.applied[a.optString("id")]?.takeIf { it.startsWith("error") }
                                ?.let { "${a.optString("label")}: $it" } }
                            actions.removeAll(done.toSet())
                            store.saveActions(actions)
                            pushActions()
                            laptopStatus = "✓ Laptop did ${done.size} phone action(s)" +
                                (if (errors.isNotEmpty()) " - ⚠ " + errors.joinToString("; ") else "")
                        }
                        if (actions.isNotEmpty()) laptop = withPending(d)
                    } else laptopStatus = "Laptop data could not be read."
                }
            } catch (e: Exception) {
                token = null
                laptopStatus = "⚠ ${e.message?.take(120)}"
            }
        }
    }

    // ------------------------------------------------------------------ phone -> laptop actions (via Google Drive)
    val actions = mutableStateListOf<org.json.JSONObject>().apply { addAll(store.loadActions()) }

    /** Handover / return / ticket update / new asset done on the phone: saved here, sent to Drive, the laptop applies
     *  it within about a minute (when it is on), then the phone gets the confirmation with the next laptop data. */
    fun queueAction(a: org.json.JSONObject, label: String) {
        a.put("id", "ph-" + System.currentTimeMillis() + "-" + (1000..9999).random())
        a.put("time", System.currentTimeMillis())
        a.put("label", label)
        actions.add(a)
        store.saveActions(actions)
        laptop?.let { laptop = withPending(it) }
        logTask("📱➡💻 " + a.optString("kind"), label)
        pushActions()
    }

    private fun pushActions() {
        viewModelScope.launch {
            val t = validToken() ?: run { laptopStatus = "⏳ Saved on the phone - connect Google Drive to send it to the laptop."; return@launch }
            try {
                val o = org.json.JSONObject().put("app", "SuperAI phone").put("time", System.currentTimeMillis())
                    .put("actions", org.json.JSONArray().apply { actions.forEach { put(it) } })
                withContext(Dispatchers.IO) { Drive.uploadNamed(t, "superai_phone_actions.json", o.toString()) }
                if (actions.isNotEmpty()) laptopStatus = "📤 ${actions.size} change(s) sent - the laptop SuperAI applies them (when it is on)."
            } catch (e: Exception) {
                token = null
                laptopStatus = "⚠ Not sent yet (${e.message?.take(80)}) - will retry."
            }
        }
    }

    /** Show the phone's changes right away (before the laptop confirms them). */
    private fun withPending(d: LaptopData): LaptopData {
        var assets = d.assets
        var tickets = d.tickets
        for (a in actions) {
            when (a.optString("kind")) {
                "handover" -> {
                    val n = a.optJSONObject("new_asset")
                    assets = if (n != null) assets + LAsset("new ⏳", n.optString("type"), n.optString("brand"), n.optString("model"),
                        n.optString("serial"), n.optString("name"), "Assigned", a.optString("user") + " ⏳", a.optString("email"),
                        a.optString("dept"), a.optString("location"), a.optString("date"), "", "", "New", "")
                    else assets.map {
                        if (it.tag == a.optString("tag")) it.copy(status = "Assigned", user = a.optString("user") + " ⏳",
                            email = a.optString("email"), dept = a.optString("dept"), since = a.optString("date"),
                            holderType = a.optString("holder_type"), company = a.optString("company"),
                            returnDue = a.optString("return_due")) else it }
                }
                "return" -> assets = assets.map {
                    if (it.tag == a.optString("tag")) it.copy(status = "In stock ⏳", user = "", since = "") else it }
                "ticket" -> tickets = tickets.map {
                    if (it.id == a.optInt("ticket")) it.copy(status = a.optString("status").ifBlank { it.status } + " ⏳",
                        assigned = a.optString("assigned").ifBlank { it.assigned }) else it }
                "asset" -> {
                    val f = a.optJSONObject("fields") ?: continue
                    assets = assets + LAsset(f.optString("tag").ifBlank { "new ⏳" }, f.optString("type"), f.optString("brand"),
                        f.optString("model"), f.optString("serial"), "", "In stock ⏳", "", "", "", f.optString("location"), "",
                        f.optString("purchase"), f.optString("warranty"), "New", "")
                }
            }
        }
        return d.copy(assets = assets, tickets = tickets)
    }

    /** Copy a laptop / Telegram chat into a new phone chat and continue it here. */
    fun continueLaptopChat(c: LChat) {
        if (busy) return
        store.saveChat(messages)
        store.currentSession = 0L
        messages.clear()
        messages.addAll(c.messages.map { it.copy() })
        store.saveChat(messages)
        store.renameSession(store.currentSession, "💻 " + c.title.take(60))
        currentSession = store.currentSession
        if (AiEngine.isLoaded) try { AiEngine.newConversation(systemPrompt(), messages) } catch (_: Throwable) {}
        historyOpen = false
        tab = 0
        status = "💻 Continuing a laptop chat on the phone"
    }

    // 🔊 read answers aloud
    var autoRead by mutableStateOf(store.autoRead)
    fun changeAutoRead(v: Boolean) { autoRead = v; store.autoRead = v; if (!v) Speech.stop() }
    private fun readAloud(key: Long, text: String) {
        if (autoRead && text.isNotBlank() && !text.startsWith("⚠")) try { Speech.play(ctx, key, text) } catch (_: Exception) { }
    }

    init {
        try { Speech.init(ctx) } catch (_: Exception) { }
        try { Notify.setup(ctx); Notify.schedule(ctx) } catch (_: Exception) { }
        if (store.driveEmail.isNotEmpty()) viewModelScope.launch {
            kotlinx.coroutines.delay(4000)
            if (actions.isNotEmpty()) pushActions()
            while (true) {                     // keep the laptop data fresh while the app is open
                refreshLaptop(quiet = true)
                kotlinx.coroutines.delay(if (tab == 2) 90_000 else 600_000)
            }
        }
        if (AiEngine.hasModel(ctx)) loadModel() else status = "No AI model yet - go to Settings and import one."
    }

    fun hasModel() = AiEngine.hasModel(ctx)
    fun modelSizeGb() = AiEngine.modelFile(ctx).length() / 1e9

    // ------------------------------------------------------------------ model
    fun loadModel() {
        if (busy) return
        busy = true
        status = "Loading AI brain… (10-30 s)"
        viewModelScope.launch {
            try {
                status = AiEngine.load(ctx, useGpu)
                AiEngine.newConversation(systemPrompt(), messages)
            } catch (t: Throwable) {
                status = "Error: ${t.message}"
            } finally {
                busy = false
            }
        }
    }

    fun setGpu(v: Boolean) {
        useGpu = v
        store.useGpu = v
        if (hasModel()) loadModel()
    }

    /** Copy a .litertlm model chosen by the user (from Downloads / USB) into private storage. */
    fun importModel(uri: Uri) {
        if (busy) return
        busy = true
        importProgress = 0f
        status = "Importing model…"
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    AiEngine.close()
                    val total = ctx.contentResolver.query(uri, null, null, null, null)?.use { c ->
                        val i = c.getColumnIndex(OpenableColumns.SIZE)
                        if (c.moveToFirst() && i >= 0) c.getLong(i) else -1L
                    } ?: -1L
                    val target = AiEngine.modelFile(ctx)
                    val tmp = File(target.parentFile, "import.tmp")
                    ctx.contentResolver.openInputStream(uri)!!.use { input ->
                        tmp.outputStream().use { out ->
                            val buf = ByteArray(8 * 1024 * 1024)
                            var done = 0L
                            while (true) {
                                val n = input.read(buf)
                                if (n < 0) break
                                out.write(buf, 0, n)
                                done += n
                                if (total > 0) importProgress = done.toFloat() / total
                            }
                        }
                    }
                    if (tmp.length() < 10_000_000) {
                        tmp.delete()
                        throw IllegalArgumentException("That file is too small to be an AI model.")
                    }
                    target.delete()
                    tmp.renameTo(target)
                }
                importProgress = -1f
                busy = false
                loadModel()
            } catch (t: Throwable) {
                importProgress = -1f
                busy = false
                status = "Import failed: ${t.message}"
            }
        }
    }

    // ------------------------------------------------------------------ chat
    fun send(text: String) {
        val t = text.trim()
        val files = pendingFiles.toList()
        if ((t.isEmpty() && files.isEmpty()) || busy || reading) return
        if (!AiEngine.isLoaded) {
            status = if (hasModel()) "Brain is still loading…" else "Import an AI model first (Settings)."
            return
        }
        if (files.isNotEmpty()) {
            pendingFiles.clear()
            sendWithFiles(t, files)
            return
        }
        // memory command: "remember ..." / "yaad rakho ..." / "یاد رکھو ..."
        val lower = t.lowercase(Locale.ROOT)
        val prefix = listOf("remember:", "remember ", "yaad rakho", "یاد رکھو").firstOrNull { lower.startsWith(it) }
        if (prefix != null) {
            val note = t.substring(prefix.length).trim(' ', ':', '-')
            if (note.isNotEmpty()) {
                addNote(note)
                messages.add(ChatMsg(true, t))
                messages.add(ChatMsg(false, "✓ Saved to memory: $note"))
                store.saveChat(messages)
                logTask("🧠 Remembered", note)
                return
            }
        }
        messages.add(ChatMsg(true, t))
        val marketWords = listOf("market", "forex", "gold", "silver", "wheat", "eur", "usd", "xau", "xag", "trend",
            "price", "news", "سونا", "مارکیٹ", "sona", "chandi", "چاندی", "buy", "sell", "trade", "plan", "entry",
            "stop", "kab", "kahan", "lot", "خرید", "بیچ")
        val snap = marketSnapshot()
        val isMarket = snap.isNotEmpty() && marketWords.any { t.lowercase(Locale.ROOT).contains(it) }
        val itSnap = if (laptop != null && Laptop.IT_WORDS.any { (" " + t.lowercase(Locale.ROOT) + " ").contains(it) })
            Laptop.snapshot(laptop, t) else ""
        val reply = ChatMsg(false, "")
        messages.add(reply)
        val idx = messages.lastIndex
        busy = true
        answering = true
        job = viewModelScope.launch {
            var acc = ""
            var web: List<Web.Result> = emptyList()
            try {
                // 1) fresh-information questions (or 🌐 switched on): look it up on the internet first
                if (webAlways || (!isMarket && itSnap.isEmpty() && Web.needsFreshInfo(t))) {
                    messages[idx] = reply.copy(text = "🌐 Searching the internet…")
                    web = searchWeb(t)
                }
                val payload = buildString {
                    if (isMarket) append(snap).append("\nUse the live data above (it is real and current).\n")
                    if (itSnap.isNotEmpty()) append(itSnap).append("\nUse the laptop data above (it is his real IT data).\n")
                    if (web.isNotEmpty()) append(Web.context(web))
                        .append("Answer using these web results, cite them like [1], [2]. ")
                    append("Question: ").append(t)
                }
                acc = streamAnswer(idx, reply, if (isMarket || itSnap.isNotEmpty() || web.isNotEmpty()) payload else t, "")
                // 2) the AI says it doesn't know -> search the internet and answer again
                if (web.isEmpty() && Web.soundsUnsure(acc)) {
                    val first = acc
                    messages[idx] = reply.copy(text = "$first\n\n🌐 Let me check the internet…")
                    web = searchWeb(t)
                    if (web.isNotEmpty()) {
                        acc = streamAnswer(idx, reply,
                            Web.context(web) + "Now answer my question again using these web results and cite them " +
                                "like [1], [2]. Question: $t", "🌐 From the internet:\n")
                    } else {
                        acc = "$first\n\n(Internet search found nothing or there is no connection.)"
                        messages[idx] = reply.copy(text = acc)
                    }
                }
                if (web.isNotEmpty()) {
                    acc += Web.sourcesLine(web)
                    messages[idx] = reply.copy(text = acc)
                }
            } catch (t2: Throwable) {
                if (acc.isEmpty()) acc = "⚠ ${t2.message ?: "stopped"}"
                messages[idx] = reply.copy(text = acc)
                // the conversation may be broken after an error/stop - start a clean one with history
                try { AiEngine.newConversation(systemPrompt(), messages.dropLast(2)) } catch (_: Throwable) {}
            } finally {
                busy = false
                answering = false
                store.saveChat(messages)
                readAloud(reply.time, acc)
                logTask(when { itSnap.isNotEmpty() -> "🏢 IT question"; isMarket -> "📈 Market question"; web.isNotEmpty() -> "🌐 Internet search"; else -> "💬 Answer" },
                    t, acc)
                scheduleBackup()
            }
        }
    }

    // ------------------------------------------------------------------ History (old chats + tasks)
    val sessions = mutableStateListOf<ChatSession>()
    val tasks = mutableStateListOf<TaskLog>()
    var currentSession by mutableStateOf(store.currentSession)
    var historySearch by mutableStateOf("")
    var historyOpen by mutableStateOf(false)

    fun openHistory() {
        if (messages.any { it.text.isNotBlank() } && !busy) store.saveChat(messages)
        historyOpen = true
        refreshHistory()
    }

    fun logTask(kind: String, title: String, detail: String = "") {
        try { store.logTask(kind, title, detail) } catch (_: Exception) { }
        currentSession = store.currentSession
    }

    /** Reload the History lists (search = words in the title or anywhere in the chat). */
    fun refreshHistory(q: String = historySearch) {
        historySearch = q
        viewModelScope.launch {
            val found = withContext(Dispatchers.IO) {
                val ql = q.trim().lowercase()
                store.searchSessions(q) to store.loadTasks().filter {
                    ql.isEmpty() || it.title.lowercase().contains(ql) || it.detail.lowercase().contains(ql) ||
                        it.kind.lowercase().contains(ql)
                }
            }
            sessions.clear(); sessions.addAll(found.first)
            tasks.clear(); tasks.addAll(found.second)
            currentSession = store.currentSession
        }
    }

    fun sessionMessages(id: Long): List<ChatMsg> = store.loadSession(id)
    fun searchSnippet(id: Long): String? = if (historySearch.isBlank()) null else store.firstMatch(id, historySearch)

    /** Open an old chat and continue it - SuperAI remembers the conversation. */
    fun openSession(id: Long) {
        if (busy) { status = "Wait until the answer is finished."; return }
        if (id == store.currentSession) { tab = 0; historyOpen = false; return }
        store.saveChat(messages)                 // the chat that is open now stays in History
        val old = store.loadSession(id)
        store.currentSession = id
        currentSession = id
        messages.clear(); messages.addAll(old)
        store.saveChat(messages)
        if (AiEngine.isLoaded) try { AiEngine.newConversation(systemPrompt(), messages) } catch (_: Throwable) {}
        status = "🕘 Continuing an old chat (${old.size} messages)"
        tab = 0
        historyOpen = false
    }

    fun renameSession(id: Long, title: String) { store.renameSession(id, title); refreshHistory(); scheduleBackup() }
    fun pinSession(id: Long, on: Boolean) { store.pinSession(id, on); refreshHistory(); scheduleBackup() }

    fun deleteSession(id: Long) {
        if (id == store.currentSession) { status = "This chat is open now - tap New first, then delete it."; return }
        store.deleteSession(id)
        refreshHistory()
        scheduleBackup()
    }

    fun deleteTask(time: Long) { store.deleteTask(time); refreshHistory() }

    /** Ask the same question again in a new chat. */
    fun askAgain(text: String) {
        if (busy) return
        newChat()
        tab = 0
        historyOpen = false
        send(text)
    }

    // ------------------------------------------------------------------ files in chat (📎 / Share to SuperAI)
    val pendingFiles = mutableStateListOf<Attachment>()
    var reading by mutableStateOf(false)

    /** Read a picture / PDF / Word / Excel / PowerPoint / text file on the phone and keep it for the next message. */
    fun attach(uri: Uri) {
        reading = true
        status = "📎 Reading ${try { Files.displayName(ctx, uri) } catch (_: Throwable) { "file" }}…"
        viewModelScope.launch {
            try {
                val a = withContext(Dispatchers.IO) { Files.read(ctx, uri) }
                pendingFiles.add(a)
                status = "📎 ${a.name} ready" + (if (a.note.isNotEmpty()) " (${a.note})" else "") + " - type what you want, or just send"
            } catch (t: Throwable) {
                status = "⚠ ${t.message ?: "could not read the file"}"
            } finally {
                reading = false
            }
        }
    }

    fun removeFile(i: Int) { if (i in pendingFiles.indices) pendingFiles.removeAt(i) }

    private val CHUNK get() = if (AiEngine.limit >= 8000) 6000 else 4500   // characters the AI reads at once (smaller for 4096 models)
    private val MAX_PARTS = 12      // big files: up to 12 parts (~70,000 characters)

    private fun sendWithFiles(question: String, files: List<Attachment>) {
        val onlyPictures = files.all { it.kind == "Picture" }
        val q = question.ifEmpty {
            if (onlyPictures) "What is in this picture? Explain it clearly, and read any text in it."
            else "Read this file and give me a clear summary: what it is, the key points, important numbers/dates, " +
                "and anything that looks wrong or needs my attention."
        }
        messages.add(ChatMsg(true, files.joinToString("\n") { "📎 ${it.name}" } + if (question.isNotEmpty()) "\n$question" else ""))
        val reply = ChatMsg(false, "")
        messages.add(reply)
        val idx = messages.lastIndex
        busy = true
        answering = true
        job = viewModelScope.launch {
            var acc = ""
            try {
                val images = files.flatMap { it.images }.take(3)
                val body = files.filter { it.text.isNotBlank() }.joinToString("\n\n") {
                    "FILE: ${it.name} (${it.kind}${if (it.note.isNotEmpty()) ", " + it.note else ""})\n-----\n${it.text}\n-----"
                }
                val recent = messages.dropLast(2).takeLast(4)
                val payload: String
                if (body.length <= CHUNK) {
                    AiEngine.newConversation(systemPrompt(), recent)
                    payload = (if (body.isNotEmpty()) body + "\n\n" else "") + "My request: $q"
                } else {
                    // big file: read it part by part, take notes, then answer from the notes (like a human would)
                    val all = Files.chunks(body, CHUNK)
                    val parts = all.take(MAX_PARTS)
                    val notes = StringBuilder()
                    for ((i, part) in parts.withIndex()) {
                        messages[idx] = reply.copy(text = "📄 Reading part ${i + 1} of ${parts.size}…")
                        AiEngine.newConversation("You read documents and take exact notes. Keep numbers, names, dates, " +
                            "amounts and table rows exactly as written. Never invent anything.", emptyList())
                        var n = ""
                        AiEngine.ask("Part ${i + 1} of ${parts.size} of the file:\n-----\n$part\n-----\n" +
                            "Write compact notes with every fact, number, name, date and table row that matters for this " +
                            "request: \"$q\". If nothing in this part matters, write only: nothing.").collect { piece ->
                            n = if (piece.startsWith(n) && n.isNotEmpty()) piece else n + piece
                        }
                        if (!n.trim().equals("nothing", true)) notes.append("[Part ${i + 1}] ").append(n.trim()).append("\n")
                    }
                    AiEngine.newConversation(systemPrompt(), recent)
                    payload = "I read ${files.joinToString { it.name }} part by part (${parts.size} parts" +
                        (if (all.size > parts.size) ", the file is very long so only the first ${parts.size} parts" else "") +
                        "). My notes from each part:\n$notes\nMy request: $q"
                }
                val prefix = if (images.isNotEmpty() && !AiEngine.canSee)
                    "(This AI model can't look at pictures, so I used the text found in it.)\n\n" else ""
                acc = streamAnswer(idx, reply, payload, prefix, images)
            } catch (t2: Throwable) {
                if (acc.isEmpty()) acc = "⚠ ${t2.message ?: "stopped"}"
                messages[idx] = reply.copy(text = acc)
                try { AiEngine.newConversation(systemPrompt(), messages.dropLast(2)) } catch (_: Throwable) {}
            } finally {
                busy = false
                answering = false
                store.saveChat(messages)
                readAloud(reply.time, acc)
                logTask("📎 Read files", files.joinToString { it.name } + " - " + q, acc)
                scheduleBackup()
            }
        }
    }

    /** 💾 under an answer: save it as Word / Excel / CSV / text where the user chose. */
    fun saveAnswer(uri: Uri, text: String, ext: String) {
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    ctx.contentResolver.openOutputStream(uri, "wt")!!.use { Files.write(it, "answer.$ext", text) }
                }
                status = "💾 Saved: " + (try { Files.displayName(ctx, uri) } catch (_: Throwable) { "file" })
                logTask("💾 Saved file", status.removePrefix("💾 Saved: ") + " (.$ext)", text)
            } catch (t: Throwable) {
                status = "⚠ Could not save: ${t.message}"
            }
        }
    }

    // ------------------------------------------------------------------ Google Drive backup
    var driveEmail by mutableStateOf(store.driveEmail)
    var driveStatus by mutableStateOf(
        if (store.lastBackup > 0) "Last backup: " + Market.dubai(store.lastBackup) else "")
    var autoBackup by mutableStateOf(store.autoBackup)
    private var token: String? = null
    private var dirty = false
    private var backupJob: Job? = null

    /** Called after the user approved access (account + permission screen). */
    fun onDriveAuthorized(accessToken: String?) {
        if (accessToken == null) { driveStatus = "Google Drive permission was not given."; return }
        token = accessToken
        viewModelScope.launch {
            driveStatus = "Connected. Checking for an old backup…"
            val email = withContext(Dispatchers.IO) { Drive.email(accessToken) }
            driveEmail = email
            store.driveEmail = email
            // new phone / fresh install: bring the data back automatically
            val emptyHere = messages.isEmpty() && notes.isEmpty() && progress.isEmpty()
            val remote = try { withContext(Dispatchers.IO) { Drive.download(accessToken) } } catch (e: Exception) { null }
            if (remote != null && emptyHere) {
                applyRestore(remote)
                driveStatus = "✓ Your data was restored from Google Drive."
            } else {
                backupNow()
            }
        }
    }

    fun onDriveError(msg: String) { driveStatus = "Google Drive: $msg" }

    fun disconnectDrive() {
        token = null; driveEmail = ""; store.driveEmail = ""; driveStatus = "Disconnected (backup in Drive is kept)."
    }

    fun changeAutoBackup(v: Boolean) { autoBackup = v; store.autoBackup = v }

    private suspend fun validToken(): String? {
        token?.let { return it }
        if (driveEmail.isEmpty()) return null
        token = Drive.silentToken(ctx)
        return token
    }

    fun backupNow() {
        viewModelScope.launch {
            val t = validToken() ?: run { driveStatus = "Tap 'Connect Google Drive' to sign in again."; return@launch }
            driveStatus = "Backing up…"
            try {
                withContext(Dispatchers.IO) { Drive.upload(t, store.exportAll()) }
                store.lastBackup = System.currentTimeMillis()
                dirty = false
                driveStatus = "✓ Backed up " + Market.dubai(store.lastBackup) + " (Drive › SuperAI Backup)"
            } catch (e: Exception) {
                token = null       // maybe expired - get a fresh one next time
                driveStatus = "Backup failed: ${e.message?.take(120)}"
            }
        }
    }

    fun restoreNow() {
        if (busy) return
        viewModelScope.launch {
            val t = validToken() ?: run { driveStatus = "Connect Google Drive first."; return@launch }
            driveStatus = "Restoring…"
            try {
                val remote = withContext(Dispatchers.IO) { Drive.download(t) }
                if (remote == null) driveStatus = "No backup found in this Google account yet."
                else { applyRestore(remote); driveStatus = "✓ Restored from Google Drive." }
            } catch (e: Exception) {
                token = null
                driveStatus = "Restore failed: ${e.message?.take(120)}"
            }
        }
    }

    private fun applyRestore(json: String) {
        store.importAll(json)
        messages.clear(); messages.addAll(store.loadChat())
        notes.clear(); notes.addAll(store.loadNotes())
        progress.clear(); progress.putAll(store.loadProgress())
        feeds.clear(); feeds.addAll(store.loadFeeds())
        useGpu = store.useGpu
        autoBackup = store.autoBackup
        currentSession = store.currentSession
        refreshHistory()
        if (AiEngine.isLoaded) try { AiEngine.newConversation(systemPrompt(), messages) } catch (_: Throwable) {}
    }

    /** Something changed -> back up automatically (at most once every 2 minutes). */
    private fun scheduleBackup() {
        dirty = true
        if (!autoBackup || driveEmail.isEmpty() || backupJob?.isActive == true) return
        backupJob = viewModelScope.launch {
            kotlinx.coroutines.delay(120_000)
            if (dirty) backupNow()
        }
    }

    /** App goes to background -> save now if there are changes. */
    fun onAppStop() { if (dirty && autoBackup && driveEmail.isNotEmpty()) backupNow() }

    /** 🌐 button in chat: always search the internet before answering. */
    var webAlways by mutableStateOf(false)

    private suspend fun searchWeb(q: String): List<Web.Result> = withContext(Dispatchers.IO) {
        try { Web.research(q) } catch (_: Exception) { emptyList() }
    }

    /** Streams one AI answer into message [idx]; returns the full text. */
    private suspend fun streamAnswer(idx: Int, reply: ChatMsg, prompt0: String, prefix: String,
                                     images: List<String> = emptyList()): String {
        // never more than the brain can hold: restart the conversation with less history if needed
        AiEngine.ensureRoom(systemPrompt(), messages.subList(0, (idx - 1).coerceAtLeast(0)).toList(), prompt0)
        val prompt = AiEngine.fit(prompt0)
        var acc = ""
        try {
            AiEngine.askWithImages(prompt, images).collect { piece ->
                // works whether the library sends small pieces or the full text so far
                acc = if (piece.startsWith(acc) && acc.isNotEmpty()) piece else acc + piece
                messages[idx] = reply.copy(text = prefix + acc)
            }
        } catch (t: Throwable) {
            if (acc.isNotEmpty() || !AiEngine.learnLimit(t.message)) throw t
            // too long for this model: it told us its real limit -> fresh conversation, shorter question, retry
            var tries = 0
            while (true) {
                try {
                    AiEngine.newConversation(systemPrompt(), if (tries == 0) messages.subList(0, (idx - 1).coerceAtLeast(0)).toList() else emptyList())
                    AiEngine.askWithImages(AiEngine.fit(prompt0), images).collect { piece ->
                        acc = if (piece.startsWith(acc) && acc.isNotEmpty()) piece else acc + piece
                        messages[idx] = reply.copy(text = prefix + acc)
                    }
                    break
                } catch (t2: Throwable) {
                    if (acc.isNotEmpty() || tries >= 3 || !AiEngine.learnLimit(t2.message)) throw t2
                    tries++
                }
            }
        }
        AiEngine.noteAnswer(acc)
        return prefix + acc
    }

    fun stop() { job?.cancel() }

    /** New chat: the old one is kept in 🕘 History (never deleted). */
    fun newChat() {
        if (busy) return
        Speech.stop()
        val had = messages.any { it.text.isNotBlank() }
        if (had) store.saveChat(messages)        // make sure the last state is in History
        store.currentSession = 0L
        currentSession = 0L
        messages.clear()
        store.saveChat(messages)
        if (AiEngine.isLoaded) try { AiEngine.newConversation(systemPrompt(), emptyList()) } catch (_: Throwable) {}
        if (had) status = "🆕 New chat. The old one is saved in 🕘 History."
        scheduleBackup()
    }

    // ------------------------------------------------------------------ memory
    fun addNote(n: String) {
        notes.add(n)
        store.saveNotes(notes)
        scheduleBackup()
        refreshConversation()
    }

    fun deleteNote(i: Int) {
        if (i in notes.indices) {
            notes.removeAt(i)
            store.saveNotes(notes)
            scheduleBackup()
            refreshConversation()
        }
    }

    private fun refreshConversation() {
        if (AiEngine.isLoaded && !busy) {
            try { AiEngine.newConversation(systemPrompt(), messages) } catch (_: Throwable) {}
        }
    }

    // ------------------------------------------------------------------ forex school
    fun teach(lesson: Lesson) {
        tab = 0
        send(
            "Teach me Forex School lesson ${lesson.num}: ${lesson.title}.\n" +
                "What to cover: ${lesson.content}\n" +
                "Teach like a patient teacher: simple words, one idea at a time, a small real example with numbers. " +
                "At the end give me a 3-question quiz and wait for my answers."
        )
    }

    fun markDone(lesson: Lesson, score: String) {
        progress[lesson.num] = "$score|" + SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(Date())
        store.saveProgress(progress)
        scheduleBackup()
    }

    // ------------------------------------------------------------------ prompt
    private fun systemPrompt(): String {
        val today = SimpleDateFormat("EEEE d MMMM yyyy", Locale.ENGLISH).format(Date())
        val mem = if (notes.isEmpty()) "" else
            "\nThings ${store.userName} asked you to remember:\n" + notes.takeLast(40).joinToString("\n") { "- $it" }
        return """You are SuperAI, ${store.userName}'s personal AI assistant running on his Android phone (the AI itself runs offline on the phone).
Today is $today.
- Reply in the same language he uses (Urdu, Roman Urdu or English). Be clear, practical and concise.
- You are a strong teacher: IT (networking, Windows Server, Microsoft 365, Azure, AWS, ITIL), German language, forex.
  Explain step by step with small examples, then check understanding with a short quiz when he is learning.
- Forex/markets: when a message contains LIVE MARKET DATA, base your answer on it: trend per timeframe, key levels,
  which events/headlines can move the price and at what Dubai time, and IF-UP / IF-DOWN scenarios with levels and an
  invalidation (stop-loss) level. When he asks for a prediction or advice, GIVE ONE clearly: direction, probability %,
  targets, the level that proves it wrong, and a concrete trade idea or "no trade". Use the SYSTEM OUTLOOK, the
  headlines and the events, explain your reasoning in simple words, and mention the past outlook accuracy.
  Be honest these are probabilities, not certainty; most retail traders lose money,
  so always include risk advice (stop-loss, risk only 1-2% per trade). If no live data is given, tell him to open the
  Markets tab first.
- TRADE PLANS: when the market data contains TRADE PLANS, use them when he asks when / where to buy or sell: the
  verdict (READY / CAREFUL / WAIT / NO TRADE), whether now is a good time and the best Dubai hours, the order type,
  entry, stop-loss, take-profit 1/2 and lot size. He places orders himself; you never trade.
- The app searches the internet for you: when a message contains WEB SEARCH RESULTS, answer from them and cite
  [1], [2]. If you do not know something or it may have changed recently, say clearly "I don't know" - the app will
  then search the internet automatically. Never invent facts, numbers or links.
- He can add files to the chat (📎): pictures/screenshots, PDF, Word, Excel, PowerPoint, CSV, text, code. The file
  content arrives in his message between ----- lines (pictures you can also see). Work on it like a personal assistant:
  summarise, answer questions about it, check for mistakes, translate, calculate totals/averages, compare, rewrite,
  extract tables or action items. Use the exact values from the file and say where you found them; never invent
  content that is not in the file. For Excel data, rows look like  "5: a | b | c"  (row number, then the cells).
- When he wants a table, sheet, Excel or CSV result, give it as ONE complete Markdown table (| col | col |) with a
  header row and all rows. When he wants a letter, report or Word document, write the complete final text with
  # headings. He can tap 💾 under your answer to save it as Word, Excel, CSV or text.
- He is IT Manager. When a message contains LAPTOP SUPERAI DATA (helpdesk tickets, inventory, licences, network,
  checklists from his laptop), answer from it exactly: ticket numbers, who has which laptop, serials, expiry dates.
  The phone only READS this data; to change it he uses the laptop SuperAI (or its Telegram bot).
- You cannot read his messages or control the phone.
- If he wants something remembered, tell him to start the message with "remember".$mem"""
    }
}
