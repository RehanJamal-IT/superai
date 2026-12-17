package com.metac.ithelp

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val Navy = Color(0xFF1F3A5F)
private val Gold = Color(0xFFD4A017)
private val Soft = Color(0xFF5B6475)
private val Red = Color(0xFFB3261E)
private const val MAX_PHOTOS = 5

class MainActivity : ComponentActivity() {
    private val shared = mutableStateListOf<Uri>()      // screenshots shared from Gallery

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        Photos.cleanup(this)
        takeShared(intent)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Navy, secondary = Gold)) { App(shared) }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        takeShared(intent)
    }

    @Suppress("DEPRECATION")
    private fun takeShared(i: Intent?) {
        if (i == null) return
        when (i.action) {
            Intent.ACTION_SEND -> i.getParcelableExtra<Uri>(Intent.EXTRA_STREAM)?.let { shared.add(it) }
            Intent.ACTION_SEND_MULTIPLE -> i.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)?.let { shared.addAll(it) }
        }
        setIntent(Intent())
    }
}

@Composable
fun App(shared: MutableList<Uri>) {
    val ctx = LocalContext.current
    val store = remember { Store(ctx) }
    var profile by remember { mutableStateOf(store.profile) }
    var tab by remember { mutableStateOf(0) }
    var editProfile by remember { mutableStateOf(!profile.ok) }

    if (BuildConfig.IT_EMAIL.isBlank()) {
        Box(Modifier.fillMaxSize().padding(32.dp), contentAlignment = Alignment.Center) {
            Text("This app was built without the IT e-mail address.\nIT: SuperAI > IT desk > 📱 Employee app > Save, " +
                "then build again.", color = Red)
        }
        return
    }
    if (editProfile) {
        ProfileScreen(profile) { p -> store.profile = p; profile = p; editProfile = false }
        return
    }
    Scaffold(
        bottomBar = {
            NavigationBar {
                listOf("🛠" to "Report", "📋" to "My requests", "💡" to "Help").forEachIndexed { i, (ic, l) ->
                    NavigationBarItem(selected = tab == i, onClick = { tab = i },
                        icon = { Text(ic, fontSize = 20.sp) }, label = { Text(l) })
                }
            }
        },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when (tab) {
                0 -> ReportScreen(store, profile, shared, onEditProfile = { editProfile = true }, onSent = { tab = 1 })
                1 -> HistoryScreen(store, profile)
                else -> HelpScreen(profile) { editProfile = true }
            }
        }
    }
}

@Composable
private fun Header(title: String, sub: String = "") {
    Column(Modifier.fillMaxWidth().background(Navy).padding(18.dp, 16.dp)) {
        Text(title, color = Color.White, fontSize = 21.sp, fontWeight = FontWeight.Bold)
        if (sub.isNotEmpty()) Text(sub, color = Color(0xFFC9D3E3), fontSize = 13.sp)
    }
}

// =============================================================== first start: who are you
@Composable
fun ProfileScreen(start: Profile, onSave: (Profile) -> Unit) {
    var p by remember { mutableStateOf(start) }
    var confirm by remember { mutableStateOf(false) }
    var checked by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState())) {
        Header("${BuildConfig.COMPANY} IT Help", "Tell us who you are (only once). IT uses this to call or find you.")
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedTextField(p.name, { p = p.copy(name = it) }, label = { Text("Full name *") }, singleLine = true,
                modifier = Modifier.fillMaxWidth())
            OutlinedTextField(p.dept, { p = p.copy(dept = it) }, label = { Text("Department / project *") },
                singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(p.phone, { p = p.copy(phone = it) }, label = { Text("Mobile number *") }, singleLine = true,
                isError = p.phone.isNotBlank() && !p.phoneOk,
                supportingText = { if (p.phone.isNotBlank() && !p.phoneOk) Text("Enter a valid mobile number (7-15 digits).") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), modifier = Modifier.fillMaxWidth())
            OutlinedTextField(p.location, { p = p.copy(location = it) }, label = { Text("Office / site / floor") },
                placeholder = { Text("e.g. C2 Tower 5th floor, or site name") }, singleLine = true,
                modifier = Modifier.fillMaxWidth())
            OutlinedTextField(p.email, { p = p.copy(email = it.trim()) }, label = { Text("Work e-mail *") },
                singleLine = true, isError = p.email.isNotBlank() && !p.emailOk,
                supportingText = { if (p.email.isNotBlank() && !p.emailOk) Text("Check the e-mail, e.g. name@metac.co.ae") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                modifier = Modifier.fillMaxWidth())
            OutlinedTextField(p.device, { p = p.copy(device = it) }, label = { Text("Computer name (optional)") },
                placeholder = { Text("on the sticker, e.g. MET-LT-045") }, singleLine = true,
                modifier = Modifier.fillMaxWidth())
            Text("Saved only on this phone. It is added to your IT requests.", color = Soft, fontSize = 12.sp)
            Button(onClick = { checked = false; confirm = true }, enabled = p.ok,
                modifier = Modifier.fillMaxWidth().height(50.dp)) {
                Text("Save", fontSize = 16.sp)
            }
        }
    }
    if (confirm) {
        AlertDialog(
            onDismissRequest = { confirm = false },
            title = { Text("Please check your details") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Name:  ${p.name}")
                    Text("Phone:  ${p.phone}")
                    Text("E-mail:  ${p.email}", fontWeight = FontWeight.Bold)
                    Text("IT will reply to this e-mail. If it is wrong, your ticket updates will not reach you.",
                        color = Soft, fontSize = 12.sp)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        androidx.compose.material3.Checkbox(checked = checked, onCheckedChange = { checked = it })
                        Text("I checked - my e-mail and number are correct")
                    }
                }
            },
            confirmButton = {
                TextButton(enabled = checked, onClick = { confirm = false; onSave(p) }) { Text("\u2713 Save") }
            },
            dismissButton = { TextButton(onClick = { confirm = false }) { Text("Go back & edit") } })
    }
}

// =============================================================== report a problem
@Composable
fun ReportScreen(store: Store, profile: Profile, shared: MutableList<Uri>, onEditProfile: () -> Unit, onSent: () -> Unit) {
    val ctx = LocalContext.current
    var kind by remember { mutableStateOf<Kind?>(null) }
    var urgency by remember { mutableStateOf(URGENCIES[1]) }
    var title by remember { mutableStateOf("") }
    var text by remember { mutableStateOf("") }
    val photos = remember { mutableStateListOf<Uri>() }
    var cameraUri by remember { mutableStateOf<Uri?>(null) }
    var busy by remember { mutableStateOf(false) }
    // 📍 location: visible + can be switched off by the employee
    var useGps by remember { mutableStateOf(store.useGps) }
    var gps by remember { mutableStateOf<Gps?>(null) }
    var gpsState by remember { mutableStateOf("") }
    fun findMe() {
        if (!useGps) return
        gpsState = "📍 finding your location…"
        Where.get(ctx) { g ->
            gps = g
            gpsState = if (g != null) "📍 Location found (±${g.accuracy.toInt()} m) - will be added so IT can find you"
            else "📍 Location not available (turn on Location in the phone settings)"
        }
    }
    val askLocation = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { r ->
        if (r.values.any { it }) findMe() else { gpsState = "📍 Location not allowed - you can still send"; gps = null }
    }
    LaunchedEffect(useGps) {
        if (useGps) {
            if (Where.allowed(ctx)) findMe()
            else askLocation.launch(arrayOf(android.Manifest.permission.ACCESS_FINE_LOCATION,
                android.Manifest.permission.ACCESS_COARSE_LOCATION))
        } else { gps = null; gpsState = "" }
    }
    var askSent by remember { mutableStateOf<Sent?>(null) }
    var pickApp by remember { mutableStateOf(false) }
    var sendTo by remember { mutableStateOf(RECIPIENTS.first()) }       // default: IT service level 1

    fun addPhoto(src: Uri) {
        if (photos.size >= MAX_PHOTOS) return
        Photos.prepare(ctx, src, photos.size + 1)?.let { photos.add(it) }
            ?: Toast.makeText(ctx, "Could not read this picture", Toast.LENGTH_SHORT).show()
    }
    LaunchedEffect(shared.size) {       // screenshots shared from the Gallery
        if (shared.isNotEmpty()) {
            val list = shared.toList(); shared.clear()
            list.forEach { addPhoto(it) }
        }
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        val u = cameraUri
        if (ok && u != null) addPhoto(u)
    }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(MAX_PHOTOS)) { uris ->
        uris.forEach { addPhoto(it) }
    }

    Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState())) {
        Header("Report an IT problem", "Hi ${profile.name.substringBefore(' ')} - tell us what is wrong, add a photo, send.")
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("1. What is the problem about?", fontWeight = FontWeight.SemiBold)
            KINDS.chunked(3).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    row.forEach { k ->
                        val sel = kind == k
                        Card(
                            colors = CardDefaults.cardColors(containerColor = if (sel) Navy else Color.White),
                            border = BorderStroke(1.dp, if (sel) Navy else Color(0xFFDDE2EA)),
                            shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.weight(1f).height(78.dp).clickable { kind = k },
                        ) {
                            Column(Modifier.fillMaxSize().padding(6.dp), horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.Center) {
                                Text(k.icon, fontSize = 22.sp)
                                Text(k.label, fontSize = 11.sp, lineHeight = 13.sp, maxLines = 2,
                                    color = if (sel) Color.White else Color(0xFF1B1F27),
                                    textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                            }
                        }
                    }
                    repeat(3 - row.size) { Spacer(Modifier.weight(1f)) }
                }
            }
            if (kind?.key == "Security") {
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFFDECEA))) {
                    Text("⚠️ Don't click anything more. If you opened a file or typed your password: disconnect " +
                        "Wi-Fi / cable now and call IT. Don't delete the e-mail.", color = Red,
                        modifier = Modifier.padding(12.dp), fontSize = 14.sp)
                }
            }
            Text("2. Describe it", fontWeight = FontWeight.SemiBold)
            OutlinedTextField(title, { title = it.take(90) }, label = { Text("Short title (optional)") },
                placeholder = { Text("e.g. Printer on 5th floor not printing") }, singleLine = true,
                modifier = Modifier.fillMaxWidth())
            OutlinedTextField(text, { text = it }, label = { Text("What happens? *") },
                placeholder = { Text(kind?.hint ?: "Since when? What did you try? What does the error say?") },
                minLines = 4, modifier = Modifier.fillMaxWidth())
            Text("🔒 Never write your password here.", color = Soft, fontSize = 12.sp)

            Text("3. Photo of the problem (screen, error, printer, cable…)", fontWeight = FontWeight.SemiBold)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = {
                    val (_, uri) = Photos.newCameraFile(ctx)
                    cameraUri = uri
                    try { camera.launch(uri) } catch (_: ActivityNotFoundException) {
                        Toast.makeText(ctx, "No camera app", Toast.LENGTH_SHORT).show()
                    }
                }, enabled = photos.size < MAX_PHOTOS, modifier = Modifier.weight(1f)) { Text("📷 Camera") }
                OutlinedButton(onClick = {
                    gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                }, enabled = photos.size < MAX_PHOTOS, modifier = Modifier.weight(1f)) { Text("🖼 Gallery / screenshot") }
            }
            if (photos.isNotEmpty()) {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    photos.forEachIndexed { i, u ->
                        Box {
                            Thumb(u)
                            Text("✕", color = Color.White, fontSize = 14.sp, modifier = Modifier.align(Alignment.TopEnd)
                                .padding(4.dp).clip(RoundedCornerShape(10.dp)).background(Color(0xAA000000))
                                .clickable { photos.removeAt(i) }.padding(6.dp, 2.dp))
                        }
                    }
                }
            }

            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("📍 Add my location", fontWeight = FontWeight.SemiBold)
                    Text(if (useGps) gpsState.ifEmpty { "IT sees where you are (office / site) to come faster" }
                        else "Off - IT will not see your location", color = Soft, fontSize = 12.sp)
                }
                androidx.compose.material3.Switch(checked = useGps, onCheckedChange = { useGps = it; store.useGps = it })
            }
            if (useGps && gps == null && gpsState.isNotEmpty() && !gpsState.contains("finding"))
                TextButton(onClick = { findMe() }) { Text("🔄 Try again") }

            Text("4. How urgent?", fontWeight = FontWeight.SemiBold)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                URGENCIES.forEach { u ->
                    val sel = urgency == u
                    val col = when (u.value) { "Critical" -> Red; "High" -> Color(0xFFE8710A); else -> Navy }
                    Column(
                        Modifier.weight(1f).clip(RoundedCornerShape(10.dp))
                            .background(if (sel) col else Color.White)
                            .border(1.dp, if (sel) col else Color(0xFFDDE2EA), RoundedCornerShape(10.dp))
                            .clickable { urgency = u }.padding(6.dp, 8.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text(u.label, color = if (sel) Color.White else col, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                        Text(u.explain, color = if (sel) Color.White else Soft, fontSize = 10.sp, lineHeight = 12.sp,
                            textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                    }
                }
            }

            Text("5. Send to", fontWeight = FontWeight.SemiBold)
            RECIPIENTS.forEach { r ->
                val sel = sendTo == r
                Row(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp))
                        .background(if (sel) Navy else Color.White)
                        .border(1.dp, if (sel) Navy else Color(0xFFDDE2EA), RoundedCornerShape(10.dp))
                        .clickable { sendTo = r }.padding(12.dp, 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    androidx.compose.material3.RadioButton(selected = sel, onClick = { sendTo = r })
                    Column(Modifier.weight(1f)) {
                        Text("${r.name} - ${r.role}", color = if (sel) Color.White else Color(0xFF1B1F27),
                            fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                        Text(r.email, color = if (sel) Color(0xFFC9D3E3) else Soft, fontSize = 12.sp)
                    }
                }
            }
            Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFFFF6DD))) {
                Text("📝 After you press the button below, choose Outlook or Gmail. Your e-mail opens ready - " +
                    "just press SEND. Soon the IT Department will contact you.",
                    color = Color(0xFF5A4500), fontSize = 13.sp, modifier = Modifier.padding(12.dp))
            }

            val ready = kind != null && text.isNotBlank() && !busy
            Button(
                onClick = { if (kind != null) pickApp = true },
                enabled = ready, modifier = Modifier.fillMaxWidth().height(54.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Gold, contentColor = Color(0xFF111111)),
            ) { Text("📨 Send to ${sendTo.name}", fontSize = 17.sp, fontWeight = FontWeight.Bold) }
            Text(if (kind == null) "Choose what the problem is about." else if (text.isBlank()) "Describe the problem."
                else "Choose Outlook or Gmail - the e-mail opens filled in, just press Send.", color = Soft, fontSize = 12.sp)
            TextButton(onClick = onEditProfile) { Text("👤 ${profile.name} · ${profile.dept} · ${profile.phone}  (change)", fontSize = 12.sp) }
        }
    }
    // ---- pop-up: send with Outlook or Gmail ----
    fun sendWith(app: String) {
        pickApp = false
        val k = kind ?: return
        busy = true
        val t = title.trim().ifEmpty { "${k.label}: " + text.trim().lineSequence().first().take(60) }
        val subject = "${Mail.TAG} $t"
        val body = Mail.body(profile, k, urgency, text, photos.size, if (useGps) gps else null, sendTo)
        val appName = if (app == Mail.GMAIL) "Gmail" else "Outlook"
        val ok = try { ctx.startActivity(Mail.intentFor(app, sendTo.email, subject, body, photos.toList())); true }
            catch (_: ActivityNotFoundException) {
                Toast.makeText(ctx, "$appName is not installed on this phone. Please choose the other one.",
                    Toast.LENGTH_LONG).show()
                false
            } catch (_: Exception) { false }
        busy = false
        if (ok) {
            val s = Sent(System.currentTimeMillis(), t, k.label, urgency.value, photos.size)
            store.saveHistory(listOf(s) + store.history())
            askSent = s
            kind = null; title = ""; text = ""; photos.clear(); urgency = URGENCIES[1]
        } else pickApp = true
    }
    if (pickApp) {
        AlertDialog(onDismissRequest = { pickApp = false },
            title = { Text("Send with which e-mail?") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Your e-mail opens with everything filled in. You only press SEND.", color = Soft, fontSize = 13.sp)
                    Button(onClick = { sendWith(Mail.OUTLOOK) }, modifier = Modifier.fillMaxWidth().height(54.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF0F6CBD), contentColor = Color.White)
                    ) { Text("📧  Outlook", fontSize = 17.sp, fontWeight = FontWeight.Bold) }
                    Button(onClick = { sendWith(Mail.GMAIL) }, modifier = Modifier.fillMaxWidth().height(54.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFDB4437), contentColor = Color.White)
                    ) { Text("✉  Gmail", fontSize = 17.sp, fontWeight = FontWeight.Bold) }
                }
            },
            confirmButton = {},
            dismissButton = { TextButton(onClick = { pickApp = false }) { Text("Cancel") } })
    }
    askSent?.let {
        AlertDialog(onDismissRequest = { askSent = null; onSent() },
            title = { Text("Almost done ✔") },
            text = { Text("Press SEND in your e-mail app (if you didn't yet) - from your Gmail or your company e-mail.\n\n" +
                "Soon the IT Department will contact you. You will get an e-mail with your ticket number - reply to " +
                "that e-mail if you want to add something.") },
            confirmButton = { TextButton(onClick = { askSent = null; onSent() }) { Text("OK") } })
    }
}

@Composable
private fun Thumb(u: Uri) {
    val ctx = LocalContext.current
    val bmp = remember(u) {
        try {
            ctx.contentResolver.openInputStream(u)?.use {
                android.graphics.BitmapFactory.decodeStream(it, null,
                    android.graphics.BitmapFactory.Options().apply { inSampleSize = 4 })
            }
        } catch (_: Exception) { null }
    }
    if (bmp != null) Image(bmp.asImageBitmap(), null, contentScale = ContentScale.Crop,
        modifier = Modifier.size(96.dp).clip(RoundedCornerShape(10.dp)))
    else Box(Modifier.size(96.dp).background(Color(0xFFDDE2EA)), contentAlignment = Alignment.Center) { Text("📷") }
}

// =============================================================== my requests
@Composable
fun HistoryScreen(store: Store, profile: Profile) {
    val ctx = LocalContext.current
    var list by remember { mutableStateOf(store.history()) }
    var addInfo by remember { mutableStateOf<Sent?>(null) }
    var number by remember { mutableStateOf("") }
    var info by remember { mutableStateOf("") }
    val fmt = remember { SimpleDateFormat("d MMM yyyy, HH:mm", Locale.ENGLISH) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Header("My requests", "Sent from this phone. Your ticket number comes by e-mail.")
        if (list.isEmpty()) Text("Nothing sent yet.", color = Soft, modifier = Modifier.padding(16.dp))
        list.forEach { s ->
            Card(colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(12.dp, 5.dp)) {
                Column(Modifier.padding(12.dp)) {
                    Text(s.title, fontWeight = FontWeight.SemiBold)
                    Text("${fmt.format(Date(s.time))} · ${s.kind} · ${s.urgency}" +
                        (if (s.photos > 0) " · 📷 ${s.photos}" else "") +
                        (if (s.ticket.isNotEmpty()) " · Ticket #${s.ticket}" else ""), color = Soft, fontSize = 12.sp)
                    TextButton(onClick = { addInfo = s; number = s.ticket; info = "" }) { Text("➕ Add info / it is still not fixed") }
                }
            }
        }
    }
    addInfo?.let { s ->
        AlertDialog(onDismissRequest = { addInfo = null },
            title = { Text("Add information") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(number, { number = it.filter(Char::isDigit).take(7) },
                        label = { Text("Ticket number (from the e-mail)") }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
                    OutlinedTextField(info, { info = it }, label = { Text("What do you want to add?") }, minLines = 3)
                }
            },
            confirmButton = {
                TextButton(enabled = info.isNotBlank(), onClick = {
                    val subject = if (number.isNotEmpty()) "[Ticket #$number] More information: ${s.title}"
                    else "${Mail.TAG} (follow-up) ${s.title}"
                    val body = "Name: ${profile.name}\nPhone: ${profile.phone}\nProblem:\n${info.trim()}\n" +
                        "--- sent from ${BuildConfig.COMPANY} IT Help app ---\n"
                    try { ctx.startActivity(Mail.intent(RECIPIENTS.first().email, subject, body, emptyList())) } catch (_: Exception) {
                        Toast.makeText(ctx, "No e-mail app found.", Toast.LENGTH_LONG).show()
                    }
                    if (number.isNotEmpty()) {
                        list = list.map { if (it.time == s.time) it.copy(ticket = number) else it }
                        store.saveHistory(list)
                    }
                    addInfo = null
                }) { Text("Open e-mail") }
            },
            dismissButton = { TextButton(onClick = { addInfo = null }) { Text("Cancel") } })
    }
}

// =============================================================== quick self-help
@Composable
fun HelpScreen(profile: Profile, onEditProfile: () -> Unit) {
    val ctx = LocalContext.current
    val tips = listOf(
        "💻 Slow / frozen computer" to "Save your work, then Restart (not Shut down). Close programs you don't use.",
        "🌐 No internet" to "Do others near you have internet? Turn Wi-Fi off and on. Check the cable is clicked in. Restart the laptop.",
        "📧 Outlook problems" to "Close Outlook completely, wait 10 seconds, open again. Check Internet. Mailbox full? Delete big old mails in 'Sent' and 'Deleted'.",
        "🖨 Printer" to "Is it on and has paper? Check the printer screen for a message (take a photo of it). Try another printer and tell us which one works.",
        "🔑 Password" to "Microsoft 365 password reset: aka.ms/sspr (if set up). Locked out? Wait 15 minutes or report it here. Never share your password.",
        "⚠️ Strange e-mail" to "Don't click links or open files. Report it here with a photo / screenshot. If you already clicked: disconnect and call IT.",
        "👥 Teams sound / camera" to "In Teams: Settings > Devices - choose the right headset/camera. Plug the headset in before the meeting starts.",
    )
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Header("Quick help", "Try this first - if it does not help, send a request.")
        tips.forEach { (t, d) ->
            Card(colors = CardDefaults.cardColors(containerColor = Color.White), shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(12.dp, 5.dp)) {
                Column(Modifier.padding(12.dp)) {
                    Text(t, fontWeight = FontWeight.SemiBold)
                    Text(d, color = Soft, fontSize = 14.sp)
                }
            }
        }
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (BuildConfig.IT_PHONE.isNotBlank()) {
                Button(onClick = {
                    try { ctx.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + BuildConfig.IT_PHONE))) } catch (_: Exception) {}
                }, colors = ButtonDefaults.buttonColors(containerColor = Red), modifier = Modifier.fillMaxWidth()) {
                    Text("📞 Emergency: call IT (${BuildConfig.IT_PHONE})")
                }
            }
            RECIPIENTS.forEach { Text("${it.name} - ${it.role}: ${it.email}", color = Soft, fontSize = 13.sp) }
            Text("${BuildConfig.TEAM} · app v${BuildConfig.VERSION_NAME}", color = Soft, fontSize = 12.sp)
            OutlinedButton(onClick = onEditProfile, modifier = Modifier.fillMaxWidth()) { Text("👤 Change my details") }
            Spacer(Modifier.width(1.dp))
        }
    }
}
