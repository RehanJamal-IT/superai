package com.rehan.superai

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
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
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

private val HGold = Color(0xFFD4A017)
private val HPanel = Color(0xFF171A23)
private val HGrey = Color(0xFF9AA3B8)
private val HText = Color(0xFFE6E6E6)
private val HRed = Color(0xFFB3261E)

/** "Today 14:05" / "Yesterday 09:30" / "12 Oct 2026, 18:40" */
fun whenText(t: Long): String {
    if (t <= 0) return ""
    val c = Calendar.getInstance().apply { timeInMillis = t }
    val now = Calendar.getInstance()
    val hm = SimpleDateFormat("HH:mm", Locale.ROOT).format(Date(t))
    val sameYear = c.get(Calendar.YEAR) == now.get(Calendar.YEAR)
    val day = c.get(Calendar.DAY_OF_YEAR)
    return when {
        sameYear && day == now.get(Calendar.DAY_OF_YEAR) -> "Today $hm"
        sameYear && day == now.get(Calendar.DAY_OF_YEAR) - 1 -> "Yesterday $hm"
        else -> SimpleDateFormat("d MMM yyyy, HH:mm", Locale.ENGLISH).format(Date(t))
    }
}

// =============================================================== HISTORY (old chats + tasks)
@Composable
fun HistoryScreen(vm: AppViewModel) {
    var page by remember { mutableStateOf(0) }            // 0 = chats, 1 = tasks
    var query by remember { mutableStateOf(vm.historySearch) }
    var openId by remember { mutableStateOf(0L) }          // chat shown read-only
    var openTask by remember { mutableStateOf<TaskLog?>(null) }

    BackHandler {
        when {
            openId != 0L -> openId = 0L
            openTask != null -> openTask = null
            else -> vm.historyOpen = false
        }
    }
    LaunchedEffect(query) {          // search while typing (small pause)
        delay(350)
        if (query != vm.historySearch) vm.refreshHistory(query)
    }

    if (openId != 0L) { ChatPreview(vm, openId) { openId = 0L }; return }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(8.dp, 6.dp), verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { vm.historyOpen = false }) { Text("← Back", color = HGold) }
            Text("🕘 History", color = HGold, fontWeight = FontWeight.Bold, fontSize = 20.sp, modifier = Modifier.weight(1f))
            TextButton(onClick = { vm.newChat(); vm.historyOpen = false }, enabled = !vm.busy) { Text("🆕 New chat") }
        }
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("💬 Chats (${vm.sessions.size})", "🛠 Tasks (${vm.tasks.size})").forEachIndexed { i, label ->
                if (page == i) Button(onClick = { }, modifier = Modifier.weight(1f)) { Text(label) }
                else OutlinedButton(onClick = { page = i }, modifier = Modifier.weight(1f)) { Text(label) }
            }
        }
        OutlinedTextField(
            value = query, onValueChange = { query = it }, singleLine = true,
            placeholder = { Text(if (page == 0) "🔍 Search in all chats…" else "🔍 Search tasks…") },
            modifier = Modifier.fillMaxWidth().padding(12.dp, 8.dp),
            trailingIcon = { if (query.isNotEmpty()) TextButton(onClick = { query = "" }) { Text("✕", color = HGrey) } },
        )
        if (page == 0) ChatList(vm) { openId = it } else TaskList(vm) { openTask = it }
    }

    openTask?.let { t -> TaskDialog(vm, t) { openTask = null } }
}

@Composable
private fun ChatList(vm: AppViewModel, onOpen: (Long) -> Unit) {
    var renameId by remember { mutableStateOf(0L) }
    var renameText by remember { mutableStateOf("") }
    var deleteId by remember { mutableStateOf(0L) }
    LazyColumn(Modifier.fillMaxSize().padding(horizontal = 10.dp)) {
        if (vm.sessions.isEmpty()) item {
            Text(if (vm.historySearch.isBlank()) "No saved chats yet. Every chat is saved here automatically - " +
                "tapping New never deletes anything." else "Nothing found for \"${vm.historySearch}\".",
                color = HGrey, modifier = Modifier.padding(16.dp))
        }
        val lap = vm.laptop?.chats.orEmpty().filter { c ->
            vm.historySearch.isBlank() || c.title.contains(vm.historySearch, true) ||
                c.messages.any { it.text.contains(vm.historySearch, true) }
        }
        if (lap.isNotEmpty()) item {
            Text("💻 Laptop & Telegram chats (${lap.size}) - tap to read, Continue copies it to the phone",
                color = HGold, fontSize = 13.sp, modifier = Modifier.padding(6.dp, 8.dp))
        }
        items(lap, key = { "lap" + it.id }) { c ->
            var show by remember { mutableStateOf(false) }
            Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF14202E)), shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp).clickable { show = !show }) {
                Column(Modifier.padding(12.dp, 10.dp)) {
                    Text((if (c.source == "phone") "📱 " else "💻 ") + c.title, color = HText, fontWeight = FontWeight.SemiBold,
                        fontSize = 15.sp, maxLines = 2)
                    Text("${whenText(c.updated)}  •  ${c.messages.size} messages", color = HGrey, fontSize = 12.sp)
                    if (show) {
                        c.messages.takeLast(12).forEach { m -> Bubble(m) }
                        TextButton(onClick = { vm.continueLaptopChat(c) }) { Text("▶ Continue on the phone", color = HGold) }
                    }
                }
            }
        }
        if (lap.isNotEmpty() && vm.sessions.isNotEmpty()) item {
            Text("📱 Phone chats", color = HGold, fontSize = 13.sp, modifier = Modifier.padding(6.dp, 8.dp))
        }
        items(vm.sessions, key = { it.id }) { s ->
            val isOpen = s.id == vm.currentSession
            Card(
                colors = CardDefaults.cardColors(containerColor = HPanel), shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp).clickable { onOpen(s.id) },
            ) {
                Column(Modifier.padding(12.dp, 10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text((if (s.pinned) "📌 " else "") + s.title, color = if (isOpen) HGold else HText,
                            fontWeight = FontWeight.SemiBold, fontSize = 15.sp, maxLines = 2, modifier = Modifier.weight(1f))
                        if (isOpen) Text(" • open now", color = HGold, fontSize = 11.sp)
                    }
                    Text("${whenText(s.updated)}  •  ${s.count} messages", color = HGrey, fontSize = 12.sp)
                    vm.searchSnippet(s.id)?.let { Text(it, color = Color(0xFFC9B26A), fontSize = 12.sp, maxLines = 2) }
                    Row {
                        TextButton(onClick = { vm.openSession(s.id) }) { Text("▶ Continue", color = HGold, fontSize = 13.sp) }
                        TextButton(onClick = { renameId = s.id; renameText = s.title }) { Text("✏", fontSize = 13.sp) }
                        TextButton(onClick = { vm.pinSession(s.id, !s.pinned) }) { Text(if (s.pinned) "Unpin" else "📌", fontSize = 13.sp) }
                        Spacer(Modifier.weight(1f))
                        if (!isOpen) TextButton(onClick = { deleteId = s.id }) { Text("🗑", fontSize = 13.sp) }
                    }
                }
            }
        }
    }
    if (renameId != 0L) AlertDialog(
        onDismissRequest = { renameId = 0L },
        title = { Text("Rename chat") },
        text = { OutlinedTextField(value = renameText, onValueChange = { renameText = it }, singleLine = true) },
        confirmButton = { TextButton(onClick = { vm.renameSession(renameId, renameText); renameId = 0L }) { Text("Save") } },
        dismissButton = { TextButton(onClick = { renameId = 0L }) { Text("Cancel") } },
    )
    if (deleteId != 0L) AlertDialog(
        onDismissRequest = { deleteId = 0L },
        title = { Text("Delete this chat?") },
        text = { Text("It will be removed from History for good (also its tasks).") },
        confirmButton = {
            Button(onClick = { vm.deleteSession(deleteId); deleteId = 0L },
                colors = ButtonDefaults.buttonColors(containerColor = HRed)) { Text("Delete") }
        },
        dismissButton = { TextButton(onClick = { deleteId = 0L }) { Text("Cancel") } },
    )
}

@Composable
private fun ChatPreview(vm: AppViewModel, id: Long, onClose: () -> Unit) {
    val msgs = remember(id) { vm.sessionMessages(id) }
    val s = vm.sessions.firstOrNull { it.id == id }
    val list = rememberLazyListState()
    LaunchedEffect(id) { if (msgs.isNotEmpty()) list.scrollToItem(msgs.lastIndex) }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(8.dp, 6.dp), verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = onClose) { Text("← History", color = HGold) }
            Column(Modifier.weight(1f)) {
                Text(s?.title ?: "Chat", color = HText, fontWeight = FontWeight.SemiBold, maxLines = 1)
                Text("${whenText(s?.created ?: 0)}  •  ${msgs.size} messages", color = HGrey, fontSize = 12.sp)
            }
        }
        LazyColumn(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 10.dp), state = list) {
            items(msgs) { m -> Bubble(m) }
        }
        Row(Modifier.fillMaxWidth().padding(10.dp)) {
            Button(onClick = { vm.openSession(id) }, enabled = !vm.busy, modifier = Modifier.weight(1f)) {
                Text("▶ Continue this chat")
            }
        }
    }
}

@Composable
private fun TaskList(vm: AppViewModel, onOpen: (TaskLog) -> Unit) {
    LazyColumn(Modifier.fillMaxSize().padding(horizontal = 10.dp)) {
        if (vm.tasks.isEmpty()) item {
            Text(if (vm.historySearch.isBlank()) "No tasks yet. Everything I do is listed here: answers, files I read, " +
                "internet searches, saved files, alerts, READY trade plans." else "Nothing found.",
                color = HGrey, modifier = Modifier.padding(16.dp))
        }
        items(vm.tasks) { t ->
            Card(
                colors = CardDefaults.cardColors(containerColor = HPanel), shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp).clickable { onOpen(t) },
            ) {
                Column(Modifier.padding(12.dp, 9.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(t.kind, color = HGold, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        Spacer(Modifier.width(8.dp))
                        Text(whenText(t.time), color = HGrey, fontSize = 12.sp)
                    }
                    Text(t.title, color = HText, fontSize = 14.sp, maxLines = 2)
                }
            }
        }
    }
}

@Composable
private fun TaskDialog(vm: AppViewModel, t: TaskLog, onClose: () -> Unit) {
    val canAsk = t.kind.startsWith("💬") || t.kind.startsWith("🌐") || t.kind.startsWith("📈")
    val hasChat = t.sessionId != 0L && vm.sessions.any { it.id == t.sessionId }
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text("${t.kind}  •  ${whenText(t.time)}", fontSize = 16.sp) },
        text = {
            LazyColumn {
                item {
                    SelectionContainer {
                        Column {
                            Text(t.title, color = HText, fontWeight = FontWeight.SemiBold)
                            if (t.detail.isNotBlank()) {
                                Spacer(Modifier.width(4.dp))
                                Text(clean(t.detail.take(3000)), color = HGrey, fontSize = 14.sp,
                                    modifier = Modifier.padding(top = 8.dp))
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            Row {
                if (hasChat) TextButton(onClick = { onClose(); vm.openSession(t.sessionId) }) { Text("💬 Open chat") }
                if (canAsk) TextButton(onClick = { onClose(); vm.askAgain(t.title) }, enabled = !vm.busy) { Text("🔁 Ask again") }
            }
        },
        dismissButton = {
            Row {
                TextButton(onClick = { vm.deleteTask(t.time); onClose() }) { Text("🗑", color = HGrey) }
                TextButton(onClick = onClose) { Text("Close") }
            }
        },
    )
}
