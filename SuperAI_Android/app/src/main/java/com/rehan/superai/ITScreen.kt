package com.rehan.superai

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val IGold = Color(0xFFD4A017)
private val IPanel = Color(0xFF171A23)
private val IGrey = Color(0xFF9AA3B8)
private val IText = Color(0xFFE6E6E6)
private val IRed = Color(0xFFE5484D)
private val IGreen = Color(0xFF30A46C)
private val IOrange = Color(0xFFF08C00)

private fun prioColor(p: String) = when (p) { "Critical" -> IRed; "High" -> IOrange; "Low" -> IGrey; else -> IText }

/** 🏢 IT tab: the laptop SuperAI's helpdesk, inventory, licences, network and checklists (read-only, via Google Drive). */
@Composable
fun ITScreen(vm: AppViewModel) {
    var page by remember { mutableStateOf(0) }
    var q by remember { mutableStateOf("") }
    var open by remember { mutableStateOf<Any?>(null) }
    var sheet by remember { mutableStateOf<Pair<String, Any?>?>(null) }     // handover / return / ticket / add
    LaunchedEffect(Unit) {
        val d = vm.laptop
        if (d == null || System.currentTimeMillis() - d.time > 15 * 60_000) vm.refreshLaptop(quiet = true)
    }
    val d = vm.laptop
    sheet?.let { (kind, obj) ->
        when (kind) {
            "handover" -> HandoverSheet(vm, obj as LAsset?, false) { sheet = null }
            "return" -> HandoverSheet(vm, obj as LAsset, true) { sheet = null }
            "ticket" -> TicketUpdateSheet(vm, obj as LTicket) { sheet = null }
            else -> AddAssetSheet(vm) { sheet = null }
        }
        return
    }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(12.dp, 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("🏢 IT (laptop SuperAI)", color = IGold, fontWeight = FontWeight.Bold, fontSize = 19.sp)
                Text(vm.laptopStatus.ifEmpty { if (d != null) "Data from " + Market.dubai(d.time) else "Not synced yet" },
                    color = IGrey, fontSize = 12.sp, maxLines = 2)
            }
            TextButton(onClick = { vm.refreshLaptop() }) { Text("🔄") }
        }
        if (vm.laptopStatus.startsWith("🔄")) LinearProgressIndicator(Modifier.fillMaxWidth(), color = IGold)
        PendingBar(vm)
        Row(Modifier.fillMaxWidth().padding(horizontal = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { sheet = "handover" to null }, modifier = Modifier.weight(1f)) { Text("🤝 New handover form", fontSize = 13.sp) }
            OutlinedButton(onClick = { sheet = "add" to null }, modifier = Modifier.weight(1f)) { Text("➕ New device", fontSize = 13.sp) }
        }
        if (d == null) {
            Text("Here you see the laptop SuperAI: tickets, who has which laptop, software licences and expiry, " +
                "network status and joiner / leaver checklists.\n\n1. Settings > Connect Google Drive (same Google " +
                "account as the laptop).\n2. Laptop: IT desk > Connections > sign in to Google > ☁ Backup now.\n3. Tap 🔄.",
                color = IGrey, modifier = Modifier.padding(16.dp))
            return@Column
        }
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            val nOpen = d.tickets.count { it.open }
            val down = d.network.count { it.state == "DOWN" }
            val exp = d.software.count { (it.daysLeft ?: 9999) <= 30 }
            listOf("🎫 Tickets ($nOpen)", "💻 Inventory (${d.assets.size})", "📀 Licences" + if (exp > 0) " ⚠$exp" else "",
                "📡 Network" + if (down > 0) " 🔴$down" else "", "✅ Checklists (${d.checklists.size})").forEachIndexed { i, l ->
                if (page == i) Button(onClick = { }) { Text(l, fontSize = 13.sp) }
                else OutlinedButton(onClick = { page = i; q = "" }) { Text(l, fontSize = 13.sp) }
            }
        }
        if (page <= 2) OutlinedTextField(q, { q = it }, singleLine = true,
            placeholder = { Text(when (page) { 0 -> "🔍 ticket #, user, problem…"; 1 -> "🔍 name, tag, serial, model…"; else -> "🔍 software…" }) },
            modifier = Modifier.fillMaxWidth().padding(10.dp, 4.dp))
        val s = q.trim().lowercase()
        LazyColumn(Modifier.fillMaxSize().padding(horizontal = 10.dp)) {
            when (page) {
                0 -> {
                    d.helpdesk?.let { h ->
                        item {
                            Text("Open ${h.optInt("open_now")} · overdue ${h.optInt("overdue_now")} · last 30 days " +
                                "${h.optInt("total")} tickets, ${h.optInt("closed")} closed" +
                                (if (!h.isNull("csat")) " · ⭐ %.1f".format(h.optDouble("csat")) else ""),
                                color = IGrey, fontSize = 12.sp, modifier = Modifier.padding(4.dp))
                        }
                    }
                    val list = d.tickets.filter { s.isEmpty() || "#${it.id} ${it.subject} ${it.requester} ${it.category} ${it.place} ${it.assigned} ${it.details}".lowercase().contains(s) }
                        .sortedWith(compareBy<LTicket>({ !it.open }, { listOf("Critical", "High", "Normal", "Low").indexOf(it.priority) }, { it.due }))
                    items(list) { t ->
                        val expanded = open == t
                        Card(colors = CardDefaults.cardColors(containerColor = IPanel), shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp).clickable { open = if (expanded) null else t }) {
                            Column(Modifier.padding(12.dp, 9.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text("#${t.id}", color = IGold, fontWeight = FontWeight.Bold)
                                    Spacer(Modifier.width(6.dp))
                                    Text(t.priority, color = prioColor(t.priority), fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                                    Spacer(Modifier.width(6.dp))
                                    Text(t.status + if (t.overdue) " · OVERDUE" else "", color = if (t.overdue) IRed else IGrey, fontSize = 12.sp)
                                    if (t.parent > 0) Text("  🔗#${t.parent}", color = IRed, fontSize = 12.sp)
                                }
                                Text(t.subject, color = IText, fontWeight = FontWeight.SemiBold, maxLines = if (expanded) 5 else 2)
                                Text(listOf(t.requester, t.category, if (t.place.isNotBlank()) "📍 ${t.place}" else "",
                                    if (t.assigned.isNotBlank()) "👷 ${t.assigned}" else "").filter { it.isNotBlank() }.joinToString(" · "),
                                    color = IGrey, fontSize = 12.sp)
                                if (expanded) SelectionContainer {
                                    Column {
                                        if (t.phone.isNotBlank() || t.email.isNotBlank()) Text("📞 ${t.phone}  ✉ ${t.email}", color = IGrey, fontSize = 12.sp)
                                        Text(t.details, color = IText, fontSize = 14.sp, modifier = Modifier.padding(top = 6.dp))
                                        if (t.advice.isNotBlank()) {
                                            Text("🧠 SuperAI advice", color = IGold, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 8.dp))
                                            Text(clean(t.advice), color = IText, fontSize = 14.sp)
                                        }
                                        if (t.solution.isNotBlank()) Text("✅ ${t.solution}", color = IGreen, fontSize = 14.sp,
                                            modifier = Modifier.padding(top = 6.dp))
                                        Row {
                                            TextButton(onClick = { sheet = "ticket" to t }) { Text("✏ Update", color = IGold) }
                                            TextButton(onClick = { vm.tab = 0; vm.send("Help me with laptop ticket #${t.id}: what should I do first? Give clear steps.") }) {
                                                Text("💬 Ask SuperAI", color = IGold)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                1 -> {
                    if (s.isEmpty()) item {
                        Column(Modifier.padding(4.dp)) {
                            d.summary.forEach { Text("${it.first}: ${it.second}", color = IGrey, fontSize = 13.sp) }
                            TextButton(onClick = { sheet = "add" to null }) { Text("➕ New asset (received a new laptop / phone…)", color = IGold) }
                        }
                    }
                    items(d.assets.filter { s.isEmpty() || it.matches(s) }) { a ->
                        val expanded = open == a
                        Card(colors = CardDefaults.cardColors(containerColor = IPanel), shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp).clickable { open = if (expanded) null else a }) {
                            Column(Modifier.padding(12.dp, 9.dp)) {
                                Row {
                                    Text(a.tag, color = IGold, fontWeight = FontWeight.Bold)
                                    Spacer(Modifier.width(8.dp))
                                    Text("${a.type} ${a.brand} ${a.model}", color = IText, modifier = Modifier.weight(1f), maxLines = 1)
                                    Text(a.condition, color = when (a.condition) { "New" -> IGreen; "Old" -> IOrange; "Replace", "Damaged" -> IRed; else -> IGrey }, fontSize = 12.sp)
                                }
                                Text(if (a.status == "Assigned") "👤 ${a.user} since ${a.since}" +
                                    (if (a.outside) "  · ${a.holderType}${if (a.company.isNotBlank()) ": " + a.company else ""}" else "") +
                                    (if (a.returnDue.isNotBlank()) "  · ↩ ${a.returnDue}" else "") else a.status,
                                    color = if (a.status == "In stock") IGreen else IGrey, fontSize = 13.sp)
                                if (expanded) SelectionContainer {
                                    Text("SN ${a.serial}\nComputer ${a.name}\n${a.dept} ${a.location}\nBought ${a.purchase.ifBlank { "?" }} · warranty ${a.warranty.ifBlank { "?" }}" +
                                        (if (a.software.isNotBlank()) "\nSoftware: ${a.software}" else "") + (if (a.email.isNotBlank()) "\n${a.email}" else ""),
                                        color = IGrey, fontSize = 13.sp, modifier = Modifier.padding(top = 4.dp))
                                }
                                if (expanded) Row {
                                    if (a.status.startsWith("In stock")) TextButton(onClick = { sheet = "handover" to a }) { Text("🤝 Hand over + signature", color = IGold) }
                                    if (a.status == "Assigned") TextButton(onClick = { sheet = "return" to a }) { Text("↩ Return + signature", color = IGold) }
                                    if (a.status.endsWith("⏳")) Text("⏳ waiting for the laptop", color = IOrange, fontSize = 12.sp)
                                }
                            }
                        }
                    }
                }
                2 -> items(d.software.filter { s.isEmpty() || it.name.lowercase().contains(s) }) { x ->
                    val col = when { x.daysLeft == null -> IGrey; x.daysLeft < 0 -> IRed; x.daysLeft < 30 -> IRed; x.daysLeft < 60 -> IOrange; else -> IGreen }
                    Card(colors = CardDefaults.cardColors(containerColor = IPanel), shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                        Column(Modifier.padding(12.dp, 9.dp)) {
                            Text(x.name, color = IText, fontWeight = FontWeight.SemiBold)
                            Text("${x.kind} · seats ${if (x.seats > 0) x.seats else "-"} · given ${x.used} · installed ${x.installed}",
                                color = if (x.seats > 0 && (x.used > x.seats || x.installed > x.seats)) IRed else IGrey, fontSize = 13.sp)
                            Text(if (x.expiry.isBlank()) "no expiry" else "expiry ${x.expiry}" +
                                (x.daysLeft?.let { if (it < 0) " · EXPIRED" else " · $it days left" } ?: ""), color = col, fontSize = 13.sp)
                        }
                    }
                }
                3 -> {
                    if (d.network.isEmpty()) item { Text("No devices monitored on the laptop yet (IT desk > Monitor).", color = IGrey, modifier = Modifier.padding(12.dp)) }
                    items(d.network.sortedBy { it.state != "DOWN" }) { n ->
                        Row(Modifier.fillMaxWidth().padding(6.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(if (n.state == "UP") "🟢" else if (n.state == "DOWN") "🔴" else "⚪", fontSize = 18.sp)
                            Spacer(Modifier.width(8.dp))
                            Column(Modifier.weight(1f)) {
                                Text("${n.name}  ${n.site}", color = IText)
                                Text("${n.host} · ${n.state} since ${Market.dubai(n.since)}" +
                                    (n.uptime?.let { " · uptime %.2f%%".format(it) } ?: ""), color = IGrey, fontSize = 12.sp)
                            }
                        }
                    }
                    item { Text("Laptop checks every few minutes; the phone shows the last sync. Live 🔴 alerts come by Telegram.",
                        color = IGrey, fontSize = 12.sp, modifier = Modifier.padding(8.dp)) }
                }
                else -> {
                    if (d.checklists.isEmpty()) item { Text("No open joiner / leaver checklists.", color = IGrey, modifier = Modifier.padding(12.dp)) }
                    items(d.checklists) { c ->
                        Card(colors = CardDefaults.cardColors(containerColor = IPanel), shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                            Column(Modifier.padding(12.dp)) {
                                Text("${if (c.kind == "joiner") "🟢" else "🔴"} ${c.person} · ${c.kind} " +
                                    "${c.items.count { it.second }}/${c.items.size}" + if (c.day.isNotBlank()) " · ${c.day}" else "",
                                    color = IText, fontWeight = FontWeight.SemiBold)
                                c.items.forEach { (t, done) -> Text((if (done) "✅ " else "⬜ ") + t, color = if (done) IGrey else IText, fontSize = 13.sp) }
                            }
                        }
                    }
                }
            }
        }
    }
}
