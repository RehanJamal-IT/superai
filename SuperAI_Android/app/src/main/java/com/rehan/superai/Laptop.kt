package com.rehan.superai

import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

/**
 * What the laptop SuperAI uploads to Google Drive (SuperAI Backup / superai_laptop_view.json):
 * tickets, inventory, software licences, network status, joiner/leaver checklists and laptop chats.
 * The phone shows it read-only (changes are made on the laptop or by Telegram) and the phone AI can answer from it.
 */
data class LTicket(val id: Int, val subject: String, val status: String, val priority: String, val category: String,
                   val requester: String, val email: String, val phone: String, val place: String, val assigned: String,
                   val created: Long, val due: Long, val details: String, val advice: String, val solution: String,
                   val parent: Int) {
    val open get() = status != "Resolved" && status != "Closed"
    val overdue get() = open && due in 1 until System.currentTimeMillis()
}

data class LAsset(val tag: String, val type: String, val brand: String, val model: String, val serial: String,
                  val name: String, val status: String, val user: String, val email: String, val dept: String,
                  val location: String, val since: String, val purchase: String, val warranty: String,
                  val condition: String, val software: String, val holderType: String = "",
                  val company: String = "", val returnDue: String = "") {
    val outside get() = holderType == "Client" || holderType == "Consultant"
    fun matches(q: String): Boolean {
        val s = q.lowercase(Locale.ROOT)
        return listOf(tag, type, brand, model, serial, name, status, user, email, dept, location, software, holderType, company)
            .any { it.lowercase(Locale.ROOT).contains(s) }
    }
}

data class LSoftware(val name: String, val kind: String, val seats: Int, val used: Int, val installed: Int,
                     val expiry: String, val daysLeft: Int?, val portal: String)

data class LNet(val name: String, val site: String, val host: String, val state: String, val since: Long, val uptime: Double?)

data class LCheck(val kind: String, val person: String, val day: String, val items: List<Pair<String, Boolean>>)

data class LChat(val id: Long, val title: String, val source: String, val updated: Long, val messages: List<ChatMsg>)

data class LPerson(val name: String, val email: String, val dept: String, val empId: String, val mobile: String,
                   val job: String, val location: String)

data class LaptopData(val time: Long, val tickets: List<LTicket>, val assets: List<LAsset>, val software: List<LSoftware>,
                      val network: List<LNet>, val checklists: List<LCheck>, val chats: List<LChat>,
                      val summary: List<Pair<String, String>>, val helpdesk: JSONObject?,
                      val applied: Map<String, String> = emptyMap(), val people: List<LPerson> = emptyList())

object Laptop {
    private fun JSONObject.s(k: String) = if (isNull(k)) "" else optString(k, "")
    private fun arr(o: JSONObject, k: String): List<JSONObject> {
        val a = o.optJSONArray(k) ?: JSONArray()
        return (0 until a.length()).mapNotNull { a.optJSONObject(it) }
    }

    fun parse(json: String?): LaptopData? {
        if (json.isNullOrBlank()) return null
        return try {
            val o = JSONObject(json)
            LaptopData(
                time = o.optLong("time"),
                tickets = arr(o, "tickets").map {
                    LTicket(it.optInt("id"), it.s("subject"), it.s("status"), it.s("priority"), it.s("category"),
                        it.s("requester"), it.s("email"), it.s("phone"), it.s("place"), it.s("assigned"),
                        it.optLong("created"), it.optLong("due"), it.s("details"), it.s("advice"), it.s("solution"),
                        it.optInt("parent"))
                },
                assets = arr(o, "assets").map {
                    LAsset(it.s("tag"), it.s("type"), it.s("brand"), it.s("model"), it.s("serial"), it.s("name"),
                        it.s("status"), it.s("user"), it.s("email"), it.s("dept"), it.s("location"), it.s("since"),
                        it.s("purchase"), it.s("warranty"), it.s("condition"), it.s("software"),
                        it.s("holder_type"), it.s("company"), it.s("return_due"))
                },
                software = arr(o, "software").map {
                    LSoftware(it.s("name"), it.s("kind"), it.optInt("seats"), it.optInt("used"), it.optInt("installed"),
                        it.s("expiry"), if (it.isNull("days_left")) null else it.optInt("days_left"), it.s("portal"))
                },
                network = arr(o, "network").map {
                    LNet(it.s("name"), it.s("site"), it.s("host"), it.s("state"), it.optLong("since"),
                        if (it.isNull("uptime")) null else it.optDouble("uptime"))
                },
                checklists = arr(o, "checklists").map { c ->
                    LCheck(c.s("kind"), c.s("person"), c.s("day"), arr(c, "items").map { it.s("text") to it.optBoolean("done") })
                },
                chats = arr(o, "laptop_chats").map { c ->
                    LChat(c.optLong("id"), c.s("title"), c.s("source"), c.optLong("updated"),
                        arr(c, "messages").map { ChatMsg(it.optBoolean("u"), it.s("t"), it.optLong("ts")) })
                },
                summary = arr(o, "inventory_summary").map {
                    it.s("type") to "${it.optInt("total")} (stock ${it.optInt("stock")}, with users ${it.optInt("assigned")}, " +
                        "old ${it.optInt("old")})"
                },
                helpdesk = o.optJSONObject("helpdesk"),
                applied = o.optJSONObject("applied")?.let { a -> a.keys().asSequence().associateWith { a.optString(it) } } ?: emptyMap(),
                people = arr(o, "people").map {
                    LPerson(it.s("name"), it.s("email"), it.s("dept"), it.s("emp_id"), it.s("mobile"), it.s("job"), it.s("location"))
                },
            )
        } catch (_: Exception) { null }
    }

    val IT_WORDS = listOf("ticket", "helpdesk", "laptop", "computer", "desktop", "pc ", "inventory", "asset", "serial",
        "printer", "licen", "autocad", "adobe", "software", "expir", "warranty", "network", "server", "firewall", "down",
        "site", "user", "handover", "stock", "joiner", "leaver", "intune", "technician", "outage", "it ", "monitor",
        "لیپ ٹاپ", "کمپیوٹر", "ٹکٹ")

    /** Text block for the phone AI with the laptop data that matters for this question. */
    fun snapshot(d: LaptopData?, question: String): String {
        if (d == null) return ""
        val q = question.lowercase(Locale.ROOT)
        val sb = StringBuilder("LAPTOP SUPERAI DATA (synced ${Market.dubai(d.time)}; read-only on the phone):\n")
        val open = d.tickets.filter { it.open }
        sb.append("Helpdesk: ${open.size} open tickets, ${open.count { it.overdue }} overdue.\n")
        open.sortedBy { listOf("Critical", "High", "Normal", "Low").indexOf(it.priority) }.take(15).forEach {
            sb.append("- #${it.id} [${it.priority}] ${it.status} ${it.category}: ${it.subject} - ${it.requester}" +
                (if (it.place.isNotBlank()) " @ ${it.place}" else "") + (if (it.assigned.isNotBlank()) " -> ${it.assigned}" else "") +
                (if (it.overdue) " OVERDUE" else "") + "\n")
        }
        Regex("#\\s?(\\d+)").findAll(q).forEach { m ->
            d.tickets.firstOrNull { it.id == m.groupValues[1].toInt() }?.let {
                sb.append("TICKET #${it.id} details: ${it.details.take(800)}\nAdvice: ${it.advice.take(1200)}\n" +
                    (if (it.solution.isNotBlank()) "Solution: ${it.solution}\n" else ""))
            }
        }
        if (d.summary.isNotEmpty()) sb.append("Inventory: " + d.summary.joinToString("; ") { "${it.first} ${it.second}" } + "\n")
        // assets that match words of the question (names, tags, serials)
        val words = q.split(Regex("[^\\p{L}\\p{N}-]+")).filter { it.length >= 3 && it !in setOf("the", "which", "what", "laptop", "computer", "has", "who", "with", "kis", "kya", "hai", "pass") }
        val hits = d.assets.filter { a -> words.any { a.matches(it) } }.take(15)
        hits.forEach { sb.append("- ${it.tag} ${it.type} ${it.brand} ${it.model} SN ${it.serial} ${it.status}" +
            (if (it.user.isNotBlank()) " -> ${it.user} since ${it.since}" else "") + " (${it.condition})" +
            (if (it.software.isNotBlank()) " software: ${it.software}" else "") + "\n") }
        val exp = d.software.filter { (it.daysLeft ?: 9999) <= 60 }
        if (exp.isNotEmpty()) sb.append("Licences expiring: " + exp.joinToString("; ") { "${it.name} ${it.expiry} (${it.daysLeft} d)" } + "\n")
        if (q.contains("licen") || q.contains("software") || q.contains("autocad") || q.contains("adobe"))
            d.software.forEach { sb.append("- ${it.name}: seats ${it.seats}, given ${it.used}, installed ${it.installed}, expiry ${it.expiry}\n") }
        val down = d.network.filter { it.state == "DOWN" }
        sb.append(if (down.isEmpty()) "Network: all ${d.network.size} monitored devices UP.\n"
            else "Network DOWN: " + down.joinToString { "${it.name} (${it.site}) since ${Market.dubai(it.since)}" } + "\n")
        d.checklists.forEach { c -> sb.append("${c.kind} ${c.person}: ${c.items.count { it.second }}/${c.items.size} done\n") }
        return sb.toString()
    }
}
