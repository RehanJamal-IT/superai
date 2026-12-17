@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.rehan.superai

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.compose.foundation.horizontalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.gms.auth.api.identity.Identity
import androidx.activity.viewModels
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val Gold = Color(0xFFD4A017)
private val Bg = Color(0xFF0F1117)
private val Panel = Color(0xFF171A23)
private val UserBubble = Color(0xFF1F3A5F)

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    override fun onStart() {
        super.onStart()
        vm.onAppStart()          // 📰 market briefing when SuperAI opens (Briefing.kt)
    }

    override fun onStop() {
        super.onStop()
        vm.onAppStop()          // back up to Google Drive when you leave the app (if something changed)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleShare(intent)
        if (intent.getIntExtra("tab", -1) == 1) vm.tab = 1
    }

    /** Files / text shared to SuperAI from other apps (Gallery, WhatsApp, Files, Outlook, ...). */
    @Suppress("DEPRECATION")
    private fun handleShare(i: Intent?) {
        if (i == null || (i.action != Intent.ACTION_SEND && i.action != Intent.ACTION_SEND_MULTIPLE)) return
        val uris: List<Uri> = if (i.action == Intent.ACTION_SEND_MULTIPLE)
            i.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM) ?: emptyList()
        else listOfNotNull(i.getParcelableExtra<Uri>(Intent.EXTRA_STREAM))
        if (uris.isNotEmpty()) uris.forEach { vm.attach(it) }
        else i.getStringExtra(Intent.EXTRA_TEXT)?.takeIf { it.isNotBlank() }?.let {
            vm.pendingFiles.add(Attachment("Shared text", "Text", it, emptyList()))
        }
        vm.tab = 0
        setIntent(Intent())      // don't add it again after screen rotation
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleShare(intent)
        try { LiveService.startIfWanted(this) } catch (_: Exception) { }   // live market widget
        if (intent?.getIntExtra("tab", -1) == 1) vm.tab = 1     // opened from a market notification
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(primary = Gold, background = Bg, surface = Panel)) {
                App(vm)
            }
        }
    }
}

@Composable
fun App(vm: AppViewModel) {
    val askNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    val ctx = LocalContext.current
    LaunchedEffect(Unit) {
        if (!Notify.allowed(ctx)) askNotify.launch(android.Manifest.permission.POST_NOTIFICATIONS)
    }
    val tabs = listOf("💬" to "Chat", "📊" to "Markets", "🏢" to "IT", "🎓" to "Forex", "🧠" to "Memory", "⚙️" to "Settings")
    Scaffold(
        containerColor = Bg,
        bottomBar = {
            NavigationBar(containerColor = Panel) {
                tabs.forEachIndexed { i, (icon, label) ->
                    NavigationBarItem(
                        selected = vm.tab == i,
                        onClick = { vm.tab = i; vm.historyOpen = false },
                        icon = { Text(icon, fontSize = 20.sp) },
                        label = { Text(label, fontSize = 11.sp, maxLines = 1) },
                    )
                }
            }
        },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize().background(Bg)) {
            if (vm.historyOpen) HistoryScreen(vm)
            else when (vm.tab) {
                0 -> ChatScreen(vm)
                1 -> MarketsScreen(vm)
                2 -> ITScreen(vm)
                3 -> ForexScreen(vm)
                4 -> MemoryScreen(vm)
                else -> SettingsScreen(vm)
            }
        }
        if (vm.briefOpen) BriefingDialog(vm)
    }
}

// =============================================================== CHAT
@Composable
fun ChatScreen(vm: AppViewModel) {
    var input by remember { mutableStateOf("") }
    val list = rememberLazyListState()
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        uris.take(5).forEach { vm.attach(it) }
    }
    // save an answer: one launcher per file type so the file gets the right type
    var saveText by remember { mutableStateOf("") }
    val saveAs = mapOf(
        "docx" to rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document")) { u -> if (u != null) vm.saveAnswer(u, saveText, "docx") },
        "xlsx" to rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")) { u -> if (u != null) vm.saveAnswer(u, saveText, "xlsx") },
        "csv" to rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { u -> if (u != null) vm.saveAnswer(u, saveText, "csv") },
        "txt" to rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) { u -> if (u != null) vm.saveAnswer(u, saveText, "txt") },
    )
    val onSave: (String, String) -> Unit = { text, ext ->
        saveText = text
        val stamp = java.text.SimpleDateFormat("yyyy-MM-dd_HHmm", java.util.Locale.ROOT).format(java.util.Date())
        saveAs[ext]?.launch("SuperAI_$stamp.$ext")
    }
    LaunchedEffect(vm.messages.size, vm.messages.lastOrNull()?.text?.length) {
        if (vm.messages.isNotEmpty()) list.scrollToItem(vm.messages.lastIndex)
    }
    Column(Modifier.fillMaxSize().imePadding()) {
        Row(Modifier.fillMaxWidth().padding(12.dp, 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("⚡ SuperAI", color = Gold, fontWeight = FontWeight.Bold, fontSize = 20.sp)
            Spacer(Modifier.width(10.dp))
            Text(vm.status, color = Color(0xFF9AA3B8), fontSize = 12.sp, modifier = Modifier.weight(1f), maxLines = 2)
            TextButton(onClick = { vm.openHistory() }) { Text("🕘 History") }
            TextButton(onClick = { vm.newChat() }, enabled = !vm.busy) { Text("New") }
        }
        if ((vm.busy && !vm.answering) || vm.reading) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Gold)
        LazyColumn(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 10.dp), state = list) {
            if (vm.messages.isEmpty()) item {
                Text(
                    "Assalam o Alaikum ${vm.store.userName}! I run fully offline on your phone.\n\n" +
                        "Ask me anything, learn IT / German / forex, or type \"remember …\" to save something.\n" +
                        "Tap 📎 to add a picture, PDF, Word, Excel or any file - I read it and work on it. " +
                        "Tap 💾 under my answer to save it as Word / Excel.\n" +
                        "If I don't know something (or it is news), I look it up on the internet. Tap 🌐 to always search.",
                    color = Color(0xFF9AA3B8), modifier = Modifier.padding(16.dp),
                )
            }
            itemsIndexed(vm.messages) { i, m ->
                val done = !(vm.answering && i == vm.messages.lastIndex)
                Bubble(m, if (!m.fromUser && done && m.text.length > 20) onSave else null, speak = done)
            }
        }
        if (vm.pendingFiles.isNotEmpty()) {
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 8.dp)) {
                vm.pendingFiles.forEachIndexed { i, f ->
                    Card(colors = CardDefaults.cardColors(containerColor = UserBubble), shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.padding(end = 6.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(start = 10.dp)) {
                            Text("📎 ${f.name.take(28)}", color = Color(0xFFE6E6E6), fontSize = 13.sp)
                            TextButton(onClick = { vm.removeFile(i) }) { Text("✕", color = Color(0xFF9AA3B8)) }
                        }
                    }
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(8.dp), verticalAlignment = Alignment.Bottom) {
            TextButton(onClick = { pick.launch(arrayOf("*/*")) }, enabled = !vm.busy) { Text("📎", fontSize = 20.sp) }
            TextButton(onClick = { vm.webAlways = !vm.webAlways }) {
                Text("🌐", fontSize = 20.sp, color = if (vm.webAlways) Gold else Color(0xFF6B7385))
            }
            OutlinedTextField(
                value = input, onValueChange = { input = it },
                modifier = Modifier.weight(1f),
                placeholder = { Text(when {
                    vm.pendingFiles.isNotEmpty() -> "What should I do with the file?"
                    vm.webAlways -> "Search the web + answer…"
                    else -> "Message SuperAI…" }) }, maxLines = 5,
            )
            Spacer(Modifier.width(6.dp))
            if (vm.answering) {
                Button(onClick = { vm.stop() }, colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFB3261E))) {
                    Text("■")
                }
            } else {
                Button(onClick = { vm.send(input); input = "" }, enabled = (input.isNotBlank() || vm.pendingFiles.isNotEmpty()) && !vm.busy && !vm.reading) { Text("➤") }
            }
        }
    }
}

@Composable
fun Bubble(m: ChatMsg, onSave: ((String, String) -> Unit)? = null, speak: Boolean = true) {
    var menu by remember { mutableStateOf(false) }
    val ctx = LocalContext.current
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), horizontalArrangement = if (m.fromUser) Arrangement.End else Arrangement.Start) {
        Card(
            colors = CardDefaults.cardColors(containerColor = if (m.fromUser) UserBubble else Panel),
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier.widthIn(max = 330.dp),
        ) {
            SelectionContainer {
                Text(
                    if (m.text.isEmpty()) "…" else clean(m.text),
                    color = Color(0xFFE6E6E6), modifier = Modifier.padding(12.dp), fontSize = 15.sp, lineHeight = 21.sp,
                )
            }
            if (speak && !m.fromUser && m.text.length > 1) {      // 🔊 every answer can be read aloud
                Row(Modifier.padding(start = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    val mine = Speech.current == m.time
                    when {
                        mine && Speech.state == "speaking" -> {
                            TextButton(onClick = { Speech.pause() }) { Text("⏸ Pause", color = Gold, fontSize = 13.sp) }
                            TextButton(onClick = { Speech.stop() }) { Text("⏹ Stop", color = Gold, fontSize = 13.sp) }
                        }
                        mine && Speech.state == "paused" -> {
                            TextButton(onClick = { Speech.play(ctx, m.time, m.text) }) { Text("▶ Resume", color = Gold, fontSize = 13.sp) }
                            TextButton(onClick = { Speech.stop() }) { Text("⏹ Stop", color = Gold, fontSize = 13.sp) }
                        }
                        else -> TextButton(onClick = { Speech.play(ctx, m.time, m.text) }) { Text("🔊 Play", color = Gold, fontSize = 13.sp) }
                    }
                }
                if (Speech.current == m.time && Speech.note.isNotEmpty())
                    Text(Speech.note, color = Color(0xFFF08C00), fontSize = 11.sp, modifier = Modifier.padding(start = 12.dp, bottom = 4.dp))
            }
            if (onSave != null) {
                Box(Modifier.padding(start = 4.dp, bottom = 2.dp)) {
                    TextButton(onClick = { menu = true }) { Text("💾 Save as file", color = Gold, fontSize = 13.sp) }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        listOf("Word (.docx)" to "docx", "Excel (.xlsx)" to "xlsx", "CSV (.csv)" to "csv", "Text (.txt)" to "txt")
                            .forEach { (label, ext) ->
                                DropdownMenuItem(text = { Text(label) }, onClick = { menu = false; onSave(m.text, ext) })
                            }
                    }
                }
            }
        }
    }
}

/** Light markdown cleanup for plain-text display. */
fun clean(s: String) = s.replace("**", "").replace(Regex("(?m)^#{1,6}\\s*"), "").replace(Regex("(?m)^\\s*[-*]\\s+"), "• ")

// =============================================================== MARKETS (live)
@Composable
fun MarketsScreen(vm: AppViewModel) {
    DisposableEffect(Unit) {
        vm.startMarkets()
        onDispose { vm.stopMarkets() }
    }
    var symTab by remember { mutableStateOf(0) }
    var actionFor by remember { mutableStateOf<String?>(null) }
    var logFrom by remember { mutableStateOf<JTrade?>(null) }
    Column(Modifier.fillMaxSize().background(MUi.Bg).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 14.dp)) {
        // ---- header (design A)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(if (vm.briefUrdu) "مارکیٹس" else "Markets", color = MUi.Text, fontWeight = FontWeight.Bold, fontSize = 22.sp)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(7.dp).background(if (vm.marketStatus.startsWith("🟢")) MUi.Up else MUi.Muted, CircleShape))
                    Spacer(Modifier.width(6.dp))
                    Text(vm.marketStatus.removePrefix("🟢 ").ifEmpty { "Connecting…" }, color = MUi.Muted, fontSize = 12.sp)
                }
            }
            OutlinedButton(onClick = { vm.openBriefing(force = true) }) {
                Text(if (vm.briefUrdu) "بریفنگ" else "Briefing", color = MUi.Text, fontSize = 13.sp)
            }
            Spacer(Modifier.width(6.dp))
            Button(onClick = { vm.askMarketAnalysis() }, enabled = !vm.busy && vm.quotes.isNotEmpty(),
                colors = ButtonDefaults.buttonColors(containerColor = MUi.Gold, contentColor = Color(0xFF1A1306))) {
                Text("AI", fontWeight = FontWeight.Bold, fontSize = 13.sp)
            }
        }
        Spacer(Modifier.height(12.dp))
        val mainSyms = Market.SYMBOLS.filter { it.key == "EURUSD" || it.key == "GOLD" }
        val otherSyms = Market.SYMBOLS.filter { it !in mainSyms }
        val tabSyms = listOf(mainSyms) + otherSyms.map { listOf(it) }
        val tabNames = listOf(if (vm.briefUrdu) "اہم" else "Main") + otherSyms.map { it.name.substringBefore(" (") }
        val shown = tabSyms.getOrElse(symTab) { mainSyms }
        androidx.compose.runtime.SideEffect { vm.liveKeys = shown.map { it.key } }
        val now = System.currentTimeMillis()
        // ---- 🚦 news filter: can I trade now? + next big news
        TradeNowRow(Briefing.tradeStatus(vm.events, now, vm.briefUrdu, shown), vm.briefUrdu)
        Spacer(Modifier.height(12.dp))
        SessionStrip(now, vm.briefUrdu)
        Spacer(Modifier.height(12.dp))
        SymbolTabs(tabNames, symTab) { symTab = it }
        Spacer(Modifier.height(10.dp))
        var planFor by remember { mutableStateOf<String?>(null) }
        var alertFor by remember { mutableStateOf<String?>(null) }
        shown.forEach { s ->
            ProQuoteCard(s, vm.quotes[s.key], vm.analyses[s.key], vm.outlooks[s.key], vm.plans[s.key],
                Briefing.newsStatus(s, vm.events, now, vm.briefUrdu)) { actionFor = s.key }
            Spacer(Modifier.height(10.dp))
        }
        NewsWeek(Briefing.newsThisWeek(vm.events, now, vm.briefUrdu, shown), vm.briefUrdu, vm.events.isEmpty())
        Spacer(Modifier.height(12.dp))
        JournalSection(vm, logFrom) { logFrom = null }
        actionFor?.let { k ->
            val s = Market.SYMBOLS.first { it.key == k }
            AlertDialog(
                onDismissRequest = { actionFor = null },
                confirmButton = { TextButton(onClick = { actionFor = null }) { Text("Close") } },
                title = { Text(s.name) },
                text = {
                    Column {
                        TextButton(onClick = { actionFor = null; planFor = k }, modifier = Modifier.fillMaxWidth()) { Text("🧭 Trade plan") }
                        TextButton(onClick = { actionFor = null; alertFor = k }, modifier = Modifier.fillMaxWidth()) { Text("🔔 Price alert") }
                        TextButton(onClick = { actionFor = null; vm.askMarketAnalysis(s.name) }, modifier = Modifier.fillMaxWidth()) { Text("🧠 Ask AI") }
                        TextButton(onClick = {
                            actionFor = null
                            val x = vm.plans[k]?.setups?.firstOrNull()
                            logFrom = JTrade(System.currentTimeMillis(), k, x?.side ?: "BUY", x?.lots ?: 0.01,
                                vm.quotes[k]?.price ?: x?.entry ?: 0.0, x?.sl ?: 0.0, x?.tp1 ?: 0.0, x?.label ?: "", System.currentTimeMillis())
                        }, modifier = Modifier.fillMaxWidth()) { Text("📓 Log a trade") }
                    }
                },
            )
        }
        planFor?.let { k ->
            val p = vm.plans[k]
            AlertDialog(
                onDismissRequest = { planFor = null },
                confirmButton = { TextButton(onClick = { planFor = null }) { Text("OK") } },
                dismissButton = {
                    TextButton(onClick = {
                        planFor = null
                        val s = Market.SYMBOLS.first { it.key == k }
                        vm.tab = 0
                        vm.send("Check the TRADE PLAN for ${s.name} like a careful senior trader using the live data: is the timing " +
                            "good, do the news agree, is the stop-loss sensible? Then tell me clearly BUY, SELL or WAIT, at which " +
                            "price, stop-loss, take-profit, lot size and at what Dubai time.")
                    }) { Text("🧠 Ask AI") }
                },
                title = { Text("🧭 Trade plan") },
                text = {
                    Column(Modifier.verticalScroll(rememberScrollState())) {
                        Text(if (p == null) "Still calculating… (needs about 1 minute after opening Markets)" else Pro.text(p),
                            fontSize = 13.sp, lineHeight = 18.sp)
                        if (vm.balance <= 0) Text("Tip: enter your balance + risk % in Settings to get the lot size.",
                            color = Color(0xFF9AA3B8), fontSize = 11.sp)
                        Text("Rules-based plan - probabilities, not a promise. You place the order yourself; always set the stop-loss.",
                            color = Color(0xFF9AA3B8), fontSize = 11.sp)
                    }
                },
            )
        }
        alertFor?.let { k ->
            val s = Market.SYMBOLS.first { it.key == k }
            var level by remember(k) { mutableStateOf(vm.quotes[k]?.let { Market.fmt(it.price, s.digits) } ?: "") }
            var note by remember(k) { mutableStateOf("") }
            AlertDialog(
                onDismissRequest = { alertFor = null },
                confirmButton = {
                    TextButton(onClick = {
                        level.replace(",", "").toDoubleOrNull()?.let { vm.addAlert(k, it, note) }
                        alertFor = null
                    }) { Text("Add alert") }
                },
                dismissButton = { TextButton(onClick = { alertFor = null }) { Text("Cancel") } },
                title = { Text("🔔 Price alert - ${s.name}") },
                text = {
                    Column {
                        Text("Now ${Market.fmt(vm.quotes[k]?.price, s.digits)}. You get a phone notification when the price " +
                            "reaches your level (checked every few seconds while the app is open, every 15 min when closed).",
                            fontSize = 12.sp, color = Color(0xFF9AA3B8))
                        OutlinedTextField(level, { level = it }, label = { Text("Price level") }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                        OutlinedTextField(note, { note = it }, label = { Text("Note (optional)") }, singleLine = true)
                    }
                },
            )
        }
        if (vm.alerts.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            Text("🔔 My price alerts", color = Gold, fontWeight = FontWeight.SemiBold)
            vm.alerts.take(20).forEach { a ->
                val s = Market.SYMBOLS.firstOrNull { it.key == a.key }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text((if (a.triggered != 0L) "✓ " else "• ") + "${s?.name ?: a.key} ${a.cond} ${Market.fmt(a.level, s?.digits ?: 2)}" +
                        (if (a.note.isNotBlank()) " - ${a.note}" else "") +
                        (if (a.triggered != 0L) "  (hit ${Market.dubai(a.triggered)})" else ""),
                        color = if (a.triggered != 0L) Color(0xFF6B7385) else Color(0xFFE6E6E6), fontSize = 13.sp,
                        modifier = Modifier.weight(1f))
                    TextButton(onClick = { vm.deleteAlert(a.id) }) { Text("✕") }
                }
            }
        }

        val heads = Market.SYMBOLS.flatMap { Market.headlinesFor(vm.headlines, it) }.distinct().sortedByDescending { it.time }
        Spacer(Modifier.height(10.dp))
        Text("📰 Headlines for EUR/USD, gold, silver, wheat", color = Gold, fontWeight = FontWeight.SemiBold)
        if (heads.isEmpty()) Text("Loading news…", color = Color(0xFF9AA3B8), fontSize = 12.sp)
        heads.take(25).forEach { h ->
            Text("${Market.dubai(h.time)} [${h.source}]  ${h.title}", color = Color(0xFFE6E6E6), fontSize = 13.sp,
                modifier = Modifier.padding(vertical = 3.dp))
        }
        Spacer(Modifier.height(10.dp))
        Text("🌐 News sources ranked (best first)", color = Gold, fontWeight = FontWeight.SemiBold)
        val ranked = vm.sourceStats.values.sortedByDescending { it.score }
        if (ranked.isEmpty()) Text("Checking websites…", color = Color(0xFF9AA3B8), fontSize = 12.sp)
        ranked.forEach { st ->
            val ok = st.ok > 0 && st.lastError.isEmpty()
            Text(
                (if (ok) "✓ " else "✗ ") + "${st.name}  •  score ${st.score}  •  " +
                    (if (ok) "${st.items} items, newest ${st.newestMin} min old" else "not working: ${st.lastError.take(40)}"),
                color = if (ok) Color(0xFFB8C0D0) else Color(0xFF6B7385), fontSize = 12.sp, modifier = Modifier.padding(vertical = 1.dp),
            )
        }
        Text("Add or remove websites in Settings.", color = Color(0xFF6B7385), fontSize = 11.sp)
        Spacer(Modifier.height(10.dp))
        Text("Prices: Yahoo Finance (forex ~live, metals/wheat futures may be a few minutes delayed). " +
            "Analysis = probabilities, not a guarantee. Always use a stop-loss.", color = Color(0xFF6B7385), fontSize = 11.sp)
    }
}

@Composable
fun QuoteCard(s: Sym, q: Quote?, a: Analysis?, o: Market.Outlook?, acc: String?, plan: Plan?,
              onPlan: () -> Unit, onAlert: () -> Unit, news: Pair<Boolean, String>? = null, onAsk: () -> Unit) {
    Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(s.name, color = Color(0xFFE6E6E6), fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                if (q != null) {
                    Text(Market.fmt(q.price, s.digits), color = Color.White, fontWeight = FontWeight.Bold, fontSize = 18.sp)
                    Spacer(Modifier.width(8.dp))
                    Text("%+.2f%%".format(q.changePct), color = if (q.changePct >= 0) Color(0xFF30A46C) else Color(0xFFE5484D))
                } else Text("…", color = Color(0xFF9AA3B8))
            }
            if (news != null) {
                Text(news.second, color = if (news.first) Color(0xFFFF6B6B) else Color(0xFFF0A040), fontSize = 13.sp,
                    lineHeight = 19.sp, modifier = Modifier.fillMaxWidth()
                        .background(if (news.first) Color(0xFF3A1414) else Color(0xFF3A2410), RoundedCornerShape(8.dp))
                        .padding(8.dp))
                Spacer(Modifier.height(4.dp))
            }
            if (q != null && q.spark.size > 2) Spark(q.spark, if (q.changePct >= 0) Color(0xFF30A46C) else Color(0xFFE5484D))
            if (a != null) {
                val bc = when (a.bias) { "BULLISH" -> Color(0xFF30A46C); "BEARISH" -> Color(0xFFE5484D); else -> Color(0xFF9AA3B8) }
                Text("Bias ${a.bias}  •  D1 ${a.trendD1}  •  H1 ${a.trendH1}  •  RSI ${"%.0f".format(a.rsi)}", color = bc, fontSize = 12.sp)
                Text("Support ${Market.fmt(a.support, s.digits)}   Resistance ${Market.fmt(a.resistance, s.digits)}",
                    color = Color(0xFFB8C0D0), fontSize = 12.sp)
                Text("Likely today ${Market.fmt(a.dayLow, s.digits)} – ${Market.fmt(a.dayHigh, s.digits)}   " +
                    "week ${Market.fmt(a.weekLow, s.digits)} – ${Market.fmt(a.weekHigh, s.digits)}",
                    color = Color(0xFFB8C0D0), fontSize = 12.sp)
                val up = a.resistance ?: (q?.price ?: 0.0) + a.atr
                val dn = a.support ?: (q?.price ?: 0.0) - a.atr
                Text("IF UP: above ${Market.fmt(up, s.digits)} → ${Market.fmt(up + a.atr * 0.5, s.digits)}–${Market.fmt(up + a.atr, s.digits)}",
                    color = Color(0xFF30A46C), fontSize = 12.sp)
                Text("IF DOWN: below ${Market.fmt(dn, s.digits)} → ${Market.fmt(dn - a.atr, s.digits)}–${Market.fmt(dn - a.atr * 0.5, s.digits)}",
                    color = Color(0xFFE5484D), fontSize = 12.sp)
            }
            if (o != null) {
                val arrow = when (o.direction) { "UP" -> "▲"; "DOWN" -> "▼"; else -> "◆" }
                val oc = when (o.direction) { "UP" -> Color(0xFF30A46C); "DOWN" -> Color(0xFFE5484D); else -> Color(0xFFD4A017) }
                Spacer(Modifier.height(4.dp))
                Text("Outlook 24h: $arrow ${o.direction}  ${o.confidence}%  •  news ${if (o.newsScore > 0) "+" else ""}${o.newsScore}",
                    color = oc, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                Text(
                    if (o.direction == "RANGE") "Range ${Market.fmt(o.target2, s.digits)} – ${Market.fmt(o.target1, s.digits)}"
                    else "Targets ${Market.fmt(o.target1, s.digits)} / ${Market.fmt(o.target2, s.digits)}  •  wrong if ${Market.fmt(o.invalidation, s.digits)}",
                    color = Color(0xFFB8C0D0), fontSize = 12.sp,
                )
                if (acc != null) Text("Past accuracy: $acc", color = Color(0xFF9AA3B8), fontSize = 11.sp)
            }
            if (plan != null) {
                val vc = when (plan.verdict) { "READY" -> Color(0xFF30A46C); "NO TRADE" -> Color(0xFFE5484D); else -> Color(0xFFD4A017) }
                Spacer(Modifier.height(4.dp))
                Text("${Pro.icon(plan.verdict)} Trade plan: ${plan.verdict}  •  now ${plan.timeVerdict}", color = vc,
                    fontWeight = FontWeight.Bold, fontSize = 13.sp)
                plan.setups.firstOrNull()?.let { x ->
                    Text("${x.order} ${Market.fmt(x.entry, s.digits)}  •  SL ${Market.fmt(x.sl, s.digits)}  •  " +
                        "TP ${Market.fmt(x.tp1, s.digits)} / ${Market.fmt(x.tp2, s.digits)}" +
                        (x.lots?.let { "  •  lot ${"%.2f".format(it)}" } ?: ""), color = Color(0xFFB8C0D0), fontSize = 12.sp)
                }
            }
            Row {
                TextButton(onClick = onPlan) { Text("🧭 Plan") }
                TextButton(onClick = onAlert) { Text("🔔 Alert") }
                TextButton(onClick = onAsk) { Text("🧠 Ask AI") }
            }
        }
    }
}

@Composable
fun Spark(values: List<Double>, color: Color) {
    Canvas(Modifier.fillMaxWidth().height(46.dp).padding(vertical = 4.dp)) {
        val mn = values.minOrNull() ?: 0.0
        val mx = values.maxOrNull() ?: 1.0
        val span = if (mx - mn == 0.0) 1.0 else mx - mn
        val path = Path()
        values.forEachIndexed { i, v ->
            val x = size.width * i / (values.size - 1)
            val y = (size.height * (1 - (v - mn) / span)).toFloat()
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, color, style = Stroke(width = 3f))
        drawCircle(color, 5f, Offset(size.width, (size.height * (1 - (values.last() - mn) / span)).toFloat()))
    }
}

// =============================================================== FOREX
@Composable
fun ForexScreen(vm: AppViewModel) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp)) {
        Text("🎓 Forex School", color = Gold, fontWeight = FontWeight.Bold, fontSize = 20.sp)
        Text("${vm.progress.size} / ${LESSONS.size} lessons done", color = Color(0xFF9AA3B8))
        Spacer(Modifier.height(12.dp))
        Calculator()
        Spacer(Modifier.height(16.dp))
        LESSONS.forEach { l -> LessonCard(vm, l) }
        Spacer(Modifier.height(20.dp))
    }
}

@Composable
fun LessonCard(vm: AppViewModel, l: Lesson) {
    var open by remember { mutableStateOf(false) }
    var score by remember { mutableStateOf("") }
    val done = vm.progress[l.num]
    Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Column(Modifier.clickable { open = !open }.padding(12.dp)) {
            Text((if (done != null) "✓ " else "• ") + "${l.num}  ${l.title}",
                color = if (done != null) Color(0xFF30A46C) else Color(0xFFE6E6E6), fontWeight = FontWeight.SemiBold)
            if (done != null) Text("Quiz: ${done.substringBefore('|')}   ${done.substringAfter('|')}", color = Color(0xFF9AA3B8), fontSize = 12.sp)
            if (open) {
                Spacer(Modifier.height(6.dp))
                Text(l.content, color = Color(0xFFB8C0D0), fontSize = 13.sp)
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Button(onClick = { vm.teach(l) }, enabled = !vm.busy) { Text("Teach me") }
                    Spacer(Modifier.width(8.dp))
                    OutlinedTextField(score, { score = it }, Modifier.width(90.dp), placeholder = { Text("2/3") }, singleLine = true)
                    Spacer(Modifier.width(6.dp))
                    OutlinedButton(onClick = { vm.markDone(l, score.ifBlank { "-" }) }) { Text("Done") }
                }
            }
        }
    }
}

@Composable
fun Calculator() {
    var balance by remember { mutableStateOf("5000") }
    var risk by remember { mutableStateOf("1") }
    var entry by remember { mutableStateOf("") }
    var stop by remember { mutableStateOf("") }
    var symbol by remember { mutableStateOf("EURUSD") }
    var result by remember { mutableStateOf("") }
    val num = KeyboardOptions(keyboardType = KeyboardType.Decimal)
    Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text("Lot size calculator", color = Gold, fontWeight = FontWeight.SemiBold)
            Row(Modifier.padding(vertical = 6.dp)) {
                CONTRACT.keys.forEach { s ->
                    Text(s, color = if (s == symbol) Gold else Color(0xFF9AA3B8), fontSize = 12.sp,
                        fontWeight = if (s == symbol) FontWeight.Bold else FontWeight.Normal,
                        modifier = Modifier.clickable { symbol = s }.padding(end = 10.dp, top = 4.dp, bottom = 4.dp))
                }
            }
            Row {
                OutlinedTextField(balance, { balance = it }, Modifier.weight(1f), label = { Text("Balance $") }, keyboardOptions = num, singleLine = true)
                Spacer(Modifier.width(6.dp))
                OutlinedTextField(risk, { risk = it }, Modifier.weight(1f), label = { Text("Risk %") }, keyboardOptions = num, singleLine = true)
            }
            Row {
                OutlinedTextField(entry, { entry = it }, Modifier.weight(1f), label = { Text("Entry") }, keyboardOptions = num, singleLine = true)
                Spacer(Modifier.width(6.dp))
                OutlinedTextField(stop, { stop = it }, Modifier.weight(1f), label = { Text("Stop-loss") }, keyboardOptions = num, singleLine = true)
            }
            Spacer(Modifier.height(8.dp))
            Button(onClick = {
                result = try {
                    positionSize(balance.toDouble(), risk.toDouble(), entry.toDouble(), stop.toDouble(), symbol)
                } catch (e: Exception) { "Fill all numbers correctly." }
            }) { Text("Calculate") }
            if (result.isNotEmpty()) Text(result, color = Color(0xFFE6E6E6), modifier = Modifier.padding(top = 8.dp))
        }
    }
}

// =============================================================== MEMORY
@Composable
fun MemoryScreen(vm: AppViewModel) {
    var input by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text("🧠 Memory", color = Gold, fontWeight = FontWeight.Bold, fontSize = 20.sp)
        Text("SuperAI uses these facts in every answer. Saved only on this phone.", color = Color(0xFF9AA3B8), fontSize = 12.sp)
        Row(Modifier.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(input, { input = it }, Modifier.weight(1f), placeholder = { Text("Add a fact…") })
            Spacer(Modifier.width(6.dp))
            Button(onClick = { if (input.isNotBlank()) { vm.addNote(input.trim()); input = "" } }) { Text("Save") }
        }
        LazyColumn(Modifier.weight(1f)) {
            itemsIndexed(vm.notes) { i, n ->
                Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                    Row(Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(n, color = Color(0xFFE6E6E6), modifier = Modifier.weight(1f))
                        TextButton(onClick = { vm.deleteNote(i) }) { Text("✕") }
                    }
                }
            }
        }
    }
}

// =============================================================== SETTINGS
@Composable
fun DriveCard(vm: AppViewModel) {
    val ctx = LocalContext.current
    val approve = rememberLauncherForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { res ->
        try {
            val r = Identity.getAuthorizationClient(ctx).getAuthorizationResultFromIntent(res.data)
            vm.onDriveAuthorized(r.accessToken)
        } catch (e: Exception) {
            vm.onDriveError(e.message ?: "permission not given")
        }
    }
    fun connect() {
        Identity.getAuthorizationClient(ctx).authorize(Drive.request())
            .addOnSuccessListener { r ->
                if (r.hasResolution()) {
                    val pi = r.pendingIntent
                    if (pi != null) approve.launch(IntentSenderRequest.Builder(pi.intentSender).build())
                    else vm.onDriveError("could not open the Google account screen")
                } else vm.onDriveAuthorized(r.accessToken)
            }
            .addOnFailureListener { e -> vm.onDriveError(e.message ?: "sign-in failed (check the Google Cloud setup)") }
    }
    Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text("☁️ Google Drive backup", color = Gold, fontWeight = FontWeight.SemiBold)
            Text(
                if (vm.driveEmail.isNotEmpty()) "Connected: ${vm.driveEmail}"
                else "Save chats, memory, Forex School progress and settings to your Google Drive. " +
                    "On a new phone: install SuperAI, tap Connect, choose the same Gmail - everything comes back.",
                color = Color(0xFFE6E6E6), fontSize = 13.sp,
            )
            if (vm.driveStatus.isNotEmpty()) Text(vm.driveStatus, color = Color(0xFF9AA3B8), fontSize = 12.sp)
            Spacer(Modifier.height(8.dp))
            if (vm.driveEmail.isEmpty()) {
                Button(onClick = { connect() }) { Text("Connect Google Drive") }
            } else {
                Row {
                    Button(onClick = { vm.backupNow() }) { Text("Backup now") }
                    Spacer(Modifier.width(8.dp))
                    OutlinedButton(onClick = { vm.restoreNow() }, enabled = !vm.busy) { Text("Restore") }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Auto backup (2 min after changes)", color = Color(0xFFE6E6E6), modifier = Modifier.weight(1f), fontSize = 13.sp)
                    Switch(checked = vm.autoBackup, onCheckedChange = { vm.changeAutoBackup(it) })
                }
                Row {
                    TextButton(onClick = { connect() }) { Text("Reconnect") }
                    TextButton(onClick = { vm.disconnectDrive() }) { Text("Disconnect") }
                }
            }
            Text("Saved in your Drive › \"SuperAI Backup\". SuperAI can only see files it made itself. " +
                "The AI model file is not uploaded (import it again on a new phone).", color = Color(0xFF6B7385), fontSize = 11.sp)
        }
    }
}

@Composable
fun FeedsCard(vm: AppViewModel) {
    var name by remember { mutableStateOf("") }
    var url by remember { mutableStateOf("") }
    Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text("📰 News websites (RSS)", color = Gold, fontWeight = FontWeight.SemiBold)
            Text("SuperAI reads these every 5 minutes. Add any site that has an RSS feed.", color = Color(0xFF9AA3B8), fontSize = 12.sp)
            vm.feeds.forEachIndexed { i, (n, u) ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(n, color = Color(0xFFE6E6E6), fontSize = 13.sp)
                        Text(u, color = Color(0xFF6B7385), fontSize = 10.sp, maxLines = 1)
                    }
                    TextButton(onClick = { vm.removeFeed(i) }) { Text("✕") }
                }
            }
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text("Name (e.g. Reuters)") }, singleLine = true)
            OutlinedTextField(url, { url = it }, Modifier.fillMaxWidth(), label = { Text("RSS link https://…") }, singleLine = true)
            Row {
                Button(onClick = { vm.addFeed(name, url); name = ""; url = "" }, enabled = url.startsWith("http")) { Text("Add") }
                Spacer(Modifier.width(8.dp))
                OutlinedButton(onClick = { vm.resetFeeds() }) { Text("Reset to default") }
            }
        }
    }
}

@Composable
fun SettingsScreen(vm: AppViewModel) {
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) vm.importModel(uri)
    }
    var name by remember { mutableStateOf(vm.store.userName) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp)) {
        Text("⚙️ Settings", color = Gold, fontWeight = FontWeight.Bold, fontSize = 20.sp)
        Spacer(Modifier.height(10.dp))
        Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
            Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("🔊 Auto-read answers", color = Gold, fontWeight = FontWeight.SemiBold)
                    Text("Read every new answer aloud. Each answer also has its own 🔊 Play button.",
                        color = Color(0xFF9AA3B8), fontSize = 12.sp)
                }
                Switch(checked = vm.autoRead, onCheckedChange = { vm.changeAutoRead(it) })
            }
        }
        Spacer(Modifier.height(10.dp))
        Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp)) {
                Text("AI model (brain)", color = Gold, fontWeight = FontWeight.SemiBold)
                Text(
                    if (vm.hasModel()) "Installed: %.2f GB  •  running on %s".format(vm.modelSizeGb(), AiEngine.backendName.ifEmpty { "-" })
                    else "No model installed yet.",
                    color = Color(0xFFE6E6E6),
                )
                Text(vm.status, color = Color(0xFF9AA3B8), fontSize = 12.sp)
                if (vm.importProgress >= 0f) {
                    LinearProgressIndicator(progress = { vm.importProgress }, modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp), color = Gold)
                    Text("Copying… %.0f%%".format(vm.importProgress * 100), color = Color(0xFF9AA3B8), fontSize = 12.sp)
                }
                Spacer(Modifier.height(8.dp))
                Button(onClick = { picker.launch(arrayOf("*/*")) }, enabled = !vm.busy) {
                    Text(if (vm.hasModel()) "Replace model (.litertlm)" else "Import model (.litertlm)")
                }
                Spacer(Modifier.height(8.dp))
                Text(
                    "Recommended for Infinix GT 30 Pro:\n" +
                        "• gemma-4-E4B-it (≈3.7 GB) - smartest, Urdu + English\n" +
                        "• gemma-4-E2B-it (≈2.6 GB) - faster, lighter\n" +
                        "Download the .litertlm file once on your laptop (huggingface.co/litert-community), copy it to the " +
                        "phone's Download folder with a USB cable, then tap Import.",
                    color = Color(0xFF9AA3B8), fontSize = 12.sp,
                )
            }
        }
        Spacer(Modifier.height(10.dp))
        TradingCard(vm)
        Spacer(Modifier.height(10.dp))
        Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Use GPU (faster)", color = Color(0xFFE6E6E6))
                        Text("Turn off if answers fail or the app closes.", color = Color(0xFF9AA3B8), fontSize = 12.sp)
                    }
                    Switch(checked = vm.useGpu, onCheckedChange = { vm.setGpu(it) }, enabled = !vm.busy)
                }
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(name, { name = it }, Modifier.weight(1f), label = { Text("Your name") }, singleLine = true)
                    Spacer(Modifier.width(6.dp))
                    OutlinedButton(onClick = { vm.store.userName = name.trim().ifEmpty { "Rehan" } }) { Text("Save") }
                }
                Spacer(Modifier.height(8.dp))
                OutlinedButton(onClick = { vm.openHistory() }) { Text("🕘 Chat & task history") }
            }
        }
        Spacer(Modifier.height(10.dp))
        DriveCard(vm)
        Spacer(Modifier.height(10.dp))
        FeedsCard(vm)
        Spacer(Modifier.height(10.dp))
        Text("SuperAI Mobile 1.4 • the AI runs offline on this phone • internet is used for live market data and web look-ups. " +
            "Your chats, memory and progress never leave the phone.",
            color = Color(0xFF6B7385), fontSize = 11.sp)
    }
}


@Composable
fun TradingCard(vm: AppViewModel) {
    val ctx = LocalContext.current
    val askNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    var bal by remember { mutableStateOf(if (vm.balance > 0) "%.0f".format(vm.balance) else "") }
    var risk by remember { mutableStateOf("%.1f".format(vm.riskPct)) }
    Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text("📈 Trading (trade plans + phone alerts)", color = Gold, fontWeight = FontWeight.SemiBold)
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(bal, { bal = it }, Modifier.weight(1f), label = { Text("Balance $") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                Spacer(Modifier.width(8.dp))
                OutlinedTextField(risk, { risk = it }, Modifier.width(110.dp), label = { Text("Risk %") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
            }
            TextButton(onClick = {
                bal.replace(",", "").toDoubleOrNull()?.let { vm.changeBalance(it) }
                risk.replace(",", ".").toDoubleOrNull()?.let { vm.changeRisk(it.coerceIn(0.1, 5.0)) }
            }) { Text("Save") }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Notify me when a trade plan is READY", color = Color(0xFFE6E6E6), modifier = Modifier.weight(1f))
                Switch(checked = vm.notifyPlans, onCheckedChange = { vm.changeNotifyPlans(it) })
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Warn me 30 min before high-impact news", color = Color(0xFFE6E6E6), modifier = Modifier.weight(1f))
                Switch(checked = vm.notifyNews, onCheckedChange = { vm.changeNotifyNews(it) })
            }
            if (!Notify.allowed(ctx)) {
                Button(onClick = { askNotify.launch(android.Manifest.permission.POST_NOTIFICATIONS) }) { Text("Allow notifications") }
            }
            Text("Checked every few seconds while SuperAI is open and every 15 minutes in the background. " +
                "Lot size uses standard contracts (EUR/USD 100,000, gold 100 oz, silver 5,000 oz) - check your broker in MT5. " +
                "SuperAI never trades - you decide.", color = Color(0xFF9AA3B8), fontSize = 11.sp)
        }
    }
}
