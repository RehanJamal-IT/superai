package com.rehan.superai

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class ChatMsg(val fromUser: Boolean, val text: String, val time: Long = System.currentTimeMillis())

/** One saved conversation in History. */
data class ChatSession(val id: Long, val title: String, val created: Long, val updated: Long, val count: Int,
                       val pinned: Boolean = false)

/** One thing SuperAI did (answered, read a file, searched the internet, saved a file, alert, backup…). */
data class TaskLog(val time: Long, val kind: String, val title: String, val detail: String = "", val sessionId: Long = 0)

/** Everything is saved as small JSON files in the app's private storage (offline, never uploaded). */
class Store(ctx: Context) {
    private val dir = File(ctx.filesDir, "store").apply { mkdirs() }
    private val sessionDir = File(dir, "sessions").apply { mkdirs() }
    private val prefs = ctx.getSharedPreferences("superai", Context.MODE_PRIVATE)
    init { Market.initCache(ctx) }

    // ---------------- current chat (also saved into History on every change)
    fun loadChat(): List<ChatMsg> = readArray("chat.json").map {
        ChatMsg(it.getBoolean("u"), it.getString("t"), it.optLong("ts"))
    }

    fun saveChat(msgs: List<ChatMsg>) {
        writeArray("chat.json", msgs.takeLast(400).map(::msgJson))
        if (msgs.any { it.text.isNotBlank() }) archive(msgs)
    }

    private fun msgJson(m: ChatMsg) = JSONObject().put("u", m.fromUser).put("t", m.text).put("ts", m.time)

    /** Id of the chat that is open now (0 = a new chat that has no History entry yet). */
    var currentSession: Long
        get() = prefs.getLong("currentSession", 0L)
        set(v) = prefs.edit().putLong("currentSession", v).apply()

    // ---------------- History: every chat is kept, "New" never deletes anything
    @Synchronized
    private fun archive(msgs: List<ChatMsg>) {
        var id = currentSession
        val index = loadSessions().toMutableList()
        val old = index.firstOrNull { it.id == id }
        if (id == 0L || old == null) {
            if (id == 0L) id = System.currentTimeMillis()
            currentSession = id
        }
        val real = msgs.filter { it.text.isNotBlank() }
        writeArray("sessions/$id.json", real.takeLast(3000).map(::msgJson))
        val s = ChatSession(id, old?.title ?: titleOf(real), old?.created ?: (real.firstOrNull()?.time ?: id),
            System.currentTimeMillis(), real.size, old?.pinned ?: false)
        index.removeAll { it.id == id }
        index.add(0, s)
        saveSessions(index)
    }

    private fun titleOf(msgs: List<ChatMsg>): String {
        val first = msgs.firstOrNull { it.fromUser }?.text ?: msgs.firstOrNull()?.text ?: "Chat"
        val t = first.lineSequence().map { it.removePrefix("📎 ").trim() }.filter { it.isNotEmpty() }
            .joinToString(" ").replace(Regex("\\s+"), " ")
        return if (t.length > 60) t.take(60) + "…" else t.ifEmpty { "Chat" }
    }

    fun loadSessions(): List<ChatSession> = readArray("sessions.json").map {
        ChatSession(it.getLong("id"), it.optString("ti", "Chat"), it.optLong("c"), it.optLong("up"), it.optInt("n"),
            it.optBoolean("p"))
    }.sortedWith(compareByDescending<ChatSession> { it.pinned }.thenByDescending { it.updated })

    private fun saveSessions(list: List<ChatSession>) {
        var keep = list.sortedWith(compareByDescending<ChatSession> { it.pinned }.thenByDescending { it.updated })
        if (keep.size > 300) {      // keep the newest 300 chats (pinned ones always stay)
            val drop = keep.filter { !it.pinned }.drop(300 - keep.count { it.pinned }.coerceAtMost(300))
            drop.forEach { File(sessionDir, "${it.id}.json").delete() }
            keep = keep - drop.toSet()
        }
        writeArray("sessions.json", keep.map {
            JSONObject().put("id", it.id).put("ti", it.title).put("c", it.created).put("up", it.updated)
                .put("n", it.count).put("p", it.pinned)
        })
    }

    fun loadSession(id: Long): List<ChatMsg> = readArray("sessions/$id.json").map {
        ChatMsg(it.getBoolean("u"), it.getString("t"), it.optLong("ts"))
    }

    @Synchronized
    fun renameSession(id: Long, title: String) =
        saveSessions(loadSessions().map { if (it.id == id) it.copy(title = title.trim().take(80).ifEmpty { "Chat" }) else it })

    @Synchronized
    fun pinSession(id: Long, on: Boolean) = saveSessions(loadSessions().map { if (it.id == id) it.copy(pinned = on) else it })

    @Synchronized
    fun deleteSession(id: Long) {
        File(sessionDir, "$id.json").delete()
        saveSessions(loadSessions().filter { it.id != id })
        saveTasks(loadTasks().filter { it.sessionId != id })
    }

    /** Search titles and the text of every saved chat. */
    fun searchSessions(q: String): List<ChatSession> {
        val all = loadSessions()
        val s = q.trim().lowercase()
        if (s.isEmpty()) return all
        return all.filter { c ->
            c.title.lowercase().contains(s) || loadSession(c.id).any { it.text.lowercase().contains(s) }
        }
    }

    /** First message that contains the search words (to show under the chat title). */
    fun firstMatch(id: Long, q: String): String? {
        val s = q.trim().lowercase()
        if (s.isEmpty()) return null
        val m = loadSession(id).firstOrNull { it.text.lowercase().contains(s) } ?: return null
        val i = m.text.lowercase().indexOf(s)
        return "…" + m.text.substring((i - 40).coerceAtLeast(0), (i + s.length + 60).coerceAtMost(m.text.length))
            .replace('\n', ' ') + "…"
    }

    // ---------------- laptop SuperAI data (from Google Drive, read-only)
    fun loadLaptop(): String? = File(dir, "laptop_view.json").takeIf { it.exists() }?.readText()
    fun saveLaptop(json: String) = File(dir, "laptop_view.json").writeText(json)

    // ---------------- things done on the phone for the laptop (handover / return / ticket) - sent via Google Drive
    fun loadActions(): List<JSONObject> = readArray("phone_actions.json")
    fun saveActions(list: List<JSONObject>) = writeArray("phone_actions.json", list.takeLast(200))

    // ---------------- task history (what SuperAI did)
    fun loadTasks(): List<TaskLog> = readArray("tasks.json").map {
        TaskLog(it.getLong("t"), it.optString("k"), it.optString("ti"), it.optString("d"), it.optLong("s"))
    }

    private fun saveTasks(list: List<TaskLog>) = writeArray("tasks.json", list.take(800).map {
        JSONObject().put("t", it.time).put("k", it.kind).put("ti", it.title).put("d", it.detail).put("s", it.sessionId)
    })

    @Synchronized
    fun logTask(kind: String, title: String, detail: String = "") {
        val t = TaskLog(System.currentTimeMillis(), kind, title.trim().take(1500), detail.take(4000),
            currentSession)
        saveTasks(listOf(t) + loadTasks())
    }

    @Synchronized
    fun deleteTask(time: Long) = saveTasks(loadTasks().filter { it.time != time })

    // ---------------- memory notes
    fun loadNotes(): List<String> = readArray("notes.json").map { it.getString("n") }
    fun saveNotes(notes: List<String>) = writeArray("notes.json", notes.map { JSONObject().put("n", it) })

    // ---------------- forex progress: lesson -> "score|date"
    fun loadProgress(): Map<String, String> {
        val f = File(dir, "forex.json")
        if (!f.exists()) return emptyMap()
        return try {
            val o = JSONObject(f.readText())
            o.keys().asSequence().associateWith { o.getString(it) }
        } catch (e: Exception) { emptyMap() }
    }

    fun saveProgress(p: Map<String, String>) {
        val o = JSONObject()
        p.forEach { (k, v) -> o.put(k, v) }
        File(dir, "forex.json").writeText(o.toString())
    }

    // ---------------- news sources (name -> RSS url), editable in Settings
    fun loadFeeds(): List<Pair<String, String>> {
        val a = readArray("feeds.json")
        if (a.isEmpty()) return Market.DEFAULT_FEEDS
        var list = a.map { it.getString("n") to it.getString("u") }
        val flag = File(dir, "feeds_v2.flag")
        if (!flag.exists()) {                       // one-time: remove dead addresses, add the new sources
            list = Market.migrateFeeds(list)
            saveFeeds(list)
            try { flag.writeText("1") } catch (_: Exception) { }
        }
        return list
    }

    fun saveFeeds(f: List<Pair<String, String>>) = writeArray("feeds.json", f.map { JSONObject().put("n", it.first).put("u", it.second) })

    // ---------------- outlook predictions log (to measure accuracy honestly)
    data class Prediction(val sym: String, val dir: String, val price: Double, val time: Long, val conf: Int,
                          val result: String = "")   // "" = waiting, HIT / MISS / FLAT

    fun loadPredictions(): List<Prediction> = readArray("predictions.json").map {
        Prediction(it.getString("s"), it.getString("d"), it.getDouble("p"), it.getLong("t"), it.getInt("c"), it.optString("r"))
    }

    fun savePredictions(p: List<Prediction>) = writeArray("predictions.json", p.takeLast(500).map {
        JSONObject().put("s", it.sym).put("d", it.dir).put("p", it.price).put("t", it.time).put("c", it.conf).put("r", it.result)
    })

    // ---------------- full backup (Google Drive)
    private val BACKUP_FILES = listOf("chat.json", "notes.json", "forex.json", "predictions.json", "feeds.json", "alerts.json",
        "sessions.json", "tasks.json")
    private val SESSION_FILE = Regex("sessions/\\d+\\.json")

    fun exportAll(): String {
        val o = JSONObject().put("app", "SuperAI Mobile").put("version", 2).put("time", System.currentTimeMillis())
        val files = JSONObject()
        BACKUP_FILES.forEach { n -> File(dir, n).takeIf { it.exists() }?.let { files.put(n, it.readText()) } }
        // every saved chat of History (the laptop can read them too: Phone sync)
        loadSessions().forEach { s ->
            File(sessionDir, "${s.id}.json").takeIf { it.exists() }?.let { files.put("sessions/${s.id}.json", it.readText()) }
        }
        o.put("files", files)
        o.put("currentSession", currentSession)
        o.put("prefs", JSONObject().put("name", userName).put("gpu", useGpu).put("autoBackup", autoBackup))
        return o.toString()
    }

    fun importAll(json: String) {
        val o = JSONObject(json)
        val files = o.getJSONObject("files")
        files.keys().forEach { n ->
            if (n in BACKUP_FILES || SESSION_FILE.matches(n)) File(dir, n).writeText(files.getString(n))
        }
        if (o.has("currentSession")) currentSession = o.optLong("currentSession")
        o.optJSONObject("prefs")?.let { p ->
            userName = p.optString("name", userName)
            useGpu = p.optBoolean("gpu", useGpu)
            autoBackup = p.optBoolean("autoBackup", true)
        }
    }

    var driveEmail: String
        get() = prefs.getString("driveEmail", "") ?: ""
        set(v) = prefs.edit().putString("driveEmail", v).apply()

    var lastBackup: Long
        get() = prefs.getLong("lastBackup", 0L)
        set(v) = prefs.edit().putLong("lastBackup", v).apply()

    var autoBackup: Boolean
        get() = prefs.getBoolean("autoBackup", true)
        set(v) = prefs.edit().putBoolean("autoBackup", v).apply()

    // ---------------- price alerts + trading settings
    fun loadAlerts(): List<PriceAlert> = readArray("alerts.json").map {
        PriceAlert(it.getLong("id"), it.getString("k"), it.getString("c"), it.getDouble("l"), it.optString("n"),
            it.getLong("cr"), it.optLong("tr"), it.optDouble("pt", 0.0))
    }

    fun saveAlerts(a: List<PriceAlert>) = writeArray("alerts.json", a.takeLast(200).map {
        JSONObject().put("id", it.id).put("k", it.key).put("c", it.cond).put("l", it.level).put("n", it.note)
            .put("cr", it.created).put("tr", it.triggered).put("pt", it.priceThen)
    })

    var balance: Double
        get() = prefs.getFloat("balance", 0f).toDouble()
        set(v) = prefs.edit().putFloat("balance", v.toFloat()).apply()

    var riskPct: Double
        get() = prefs.getFloat("riskPct", 1f).toDouble()
        set(v) = prefs.edit().putFloat("riskPct", v.toFloat()).apply()

    var notifyPlans: Boolean
        get() = prefs.getBoolean("notifyPlans", true)
        set(v) = prefs.edit().putBoolean("notifyPlans", v).apply()

    var notifyNews: Boolean
        get() = prefs.getBoolean("notifyNews", true)
        set(v) = prefs.edit().putBoolean("notifyNews", v).apply()

    /** Remember what was already notified (so the same alert is not repeated). */
    fun wasNotified(key: String, withinMs: Long = 24 * 3600_000L): Boolean =
        System.currentTimeMillis() - prefs.getLong("n_$key", 0L) < withinMs

    fun markNotified(key: String) = prefs.edit().putLong("n_$key", System.currentTimeMillis()).apply()

    // ---------------- settings
    var autoRead: Boolean
        get() = prefs.getBoolean("autoRead", false)
        set(v) = prefs.edit().putBoolean("autoRead", v).apply()

    var useGpu: Boolean
        get() = prefs.getBoolean("gpu", true)
        set(v) = prefs.edit().putBoolean("gpu", v).apply()

    var userName: String
        get() = prefs.getString("name", "Rehan") ?: "Rehan"
        set(v) = prefs.edit().putString("name", v).apply()

    // ---------------- helpers
    private fun readArray(name: String): List<JSONObject> {
        val f = File(dir, name)
        if (!f.exists()) return emptyList()
        return try {
            val a = JSONArray(f.readText())
            (0 until a.length()).map { a.getJSONObject(it) }
        } catch (e: Exception) { emptyList() }
    }

    private fun writeArray(name: String, items: List<JSONObject>) {
        val a = JSONArray()
        items.forEach { a.put(it) }
        val tmp = File(dir, "$name.tmp")
        tmp.writeText(a.toString())
        tmp.renameTo(File(dir, name))
    }
}
