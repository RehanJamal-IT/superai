package com.rehan.superai

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Paint
import android.print.PrintAttributes
import android.print.PrintManager
import android.util.Base64
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val FGold = Color(0xFFD4A017)
private val FGrey = Color(0xFF9AA3B8)
private val FText = Color(0xFFE6E6E6)
private val FRed = Color(0xFFE5484D)

// =============================================================== ✍ signature
class SignatureState {
    val strokes = mutableStateListOf<List<Offset>>()
    var current by mutableStateOf<List<Offset>>(emptyList())
    var w = 0
    var h = 0
    val empty get() = strokes.isEmpty() && current.size < 2
    fun clear() { strokes.clear(); current = emptyList() }

    /** PNG (white background, dark blue ink) as "data:image/png;base64,…" */
    fun toDataUri(): String {
        val bw = w.coerceAtLeast(10)
        val bh = h.coerceAtLeast(10)
        val bmp = Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888)
        val c = android.graphics.Canvas(bmp)
        c.drawColor(android.graphics.Color.WHITE)
        val p = Paint().apply {
            color = android.graphics.Color.rgb(11, 42, 107); strokeWidth = 5f; isAntiAlias = true
            style = Paint.Style.STROKE; strokeCap = Paint.Cap.ROUND; strokeJoin = Paint.Join.ROUND
        }
        for (s in strokes) for (i in 1 until s.size) c.drawLine(s[i - 1].x, s[i - 1].y, s[i].x, s[i].y, p)
        val out = ByteArrayOutputStream()
        // smaller file for Drive: scale to max 600 px wide
        val scaled = if (bw > 600) Bitmap.createScaledBitmap(bmp, 600, bh * 600 / bw, true) else bmp
        scaled.compress(Bitmap.CompressFormat.PNG, 100, out)
        return "data:image/png;base64," + Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
    }
}

@Composable
fun SignaturePad(sig: SignatureState, modifier: Modifier = Modifier) {
    Box(modifier.fillMaxWidth().height(190.dp).background(Color.White).border(1.dp, Color(0xFF888888))) {
        Canvas(Modifier.fillMaxSize().onSizeChanged { sig.w = it.width; sig.h = it.height }.pointerInput(Unit) {
            detectDragGestures(
                onDragStart = { sig.current = listOf(it) },
                onDrag = { ch, _ -> sig.current = sig.current + ch.position },
                onDragEnd = { if (sig.current.size > 1) sig.strokes.add(sig.current); sig.current = emptyList() },
            )
        }) {
            drawLine(Color(0xFFCCCCCC), Offset(20f, size.height - 30f), Offset(size.width - 20f, size.height - 30f), 2f)
            (sig.strokes + listOf(sig.current)).forEach { s ->
                for (i in 1 until s.size) drawLine(Color(0xFF0B2A6B), s[i - 1], s[i], 5f, cap = StrokeCap.Round)
            }
        }
        if (sig.empty) Text("Sign here with your finger", color = Color(0xFFAAAAAA), modifier = Modifier.align(Alignment.Center))
    }
}

// =============================================================== 🖨 A4 form (print / save PDF on the phone)
private fun e(s: String?) = (s ?: "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

fun formHtml(a: JSONObject, asset: LAsset?): String {
    val kind = a.optString("kind")
    val isHand = kind == "handover"
    val date = a.optString("date")
    val dateTxt = try { SimpleDateFormat("dd MMMM yyyy", Locale.ENGLISH).format(SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).parse(date)!!) } catch (_: Exception) { date }
    fun row(k: String, v: String?) = "<tr><td class='k'>${e(k)}</td><td>${e(v).ifEmpty { "&nbsp;" }}</td></tr>"
    val user = a.optString("user").ifBlank { asset?.user?.removeSuffix(" ⏳") ?: "" }
    val sw = a.optJSONArray("software")?.let { arr -> (0 until arr.length()).map { arr.optString(it) } } ?: emptyList()
    val swHtml = if (sw.isEmpty()) "<p>No software licences with this item.</p>" else
        "<table><tr><th>#</th><th>Software / licence</th></tr>" + sw.mapIndexed { i, n -> "<tr><td width='6%'>${i + 1}</td><td>${e(n)}</td></tr>" }.joinToString("") + "</table>"
    val sig = a.optString("signature")
    val htype = a.optString("holder_type").ifBlank { asset?.holderType?.ifBlank { "METAC Staff" } ?: "METAC Staff" }
    val outside = htype == "Client" || htype == "Consultant"
    val comp = a.optString("company").ifBlank { asset?.company ?: "" }
    val terms = if (isHand && outside) "1. The above items are the property of METAC General and are lent to the ${htype.lowercase()} " +
        (if (comp.isNotBlank()) "($comp) " else "") + "for project work only.<br>" +
        "2. The receiver will keep them safe, use them only for this project, will not install unlicensed software and will not give them to another person.<br>" +
        "3. Loss, theft or damage must be reported to the METAC IT Department immediately; the receiver's company is responsible for lost or damaged items.<br>" +
        "4. All items must be returned to METAC IT " + (a.optString("return_due").takeIf { it.isNotBlank() }?.let { "by $it " } ?: "on request ") +
        "or at the end of the project. Company data on the device must not be copied."
    else if (isHand) "1. The above items are company property, given to the employee for company work only.<br>" +
        "2. The employee will keep them safe and in good condition, will not install unlicensed software and will not give them to another person.<br>" +
        "3. Loss, theft or damage must be reported to the IT Department immediately.<br>" +
        "4. All items must be returned to IT on request or before the last working day."
    else "The IT Department confirms receiving the above items back from the employee in the condition stated."
    return """<html><head><meta charset='utf-8'><style>
@page { size: A4; margin: 12mm 14mm; }
body{font-family:Arial,Helvetica,sans-serif;font-size:10.5pt;color:#111}
table{border-collapse:collapse;width:100%} td,th{border:1px solid #9aa4b2;padding:5px 7px;vertical-align:top}
th{background:#1f3a5f;color:#fff;text-align:left} .k{background:#eef2f7;width:30%;font-weight:bold}
.sec{background:#1f3a5f;color:#fff;font-weight:bold;padding:4px 7px;margin:10px 0 0 0}
</style></head><body>
<table style='border:none'><tr><td style='border:none;border-bottom:3px solid #d4a017'>
<span style='font-size:20pt;font-weight:bold;color:#1f3a5f'>METAC General</span><br>
<span style='font-size:13pt;font-weight:bold;color:#444'>IT Department</span></td>
<td style='border:none;border-bottom:3px solid #d4a017;text-align:right'>
<span style='font-size:13pt;font-weight:bold'>${if (isHand) "IT Equipment Handover Form" else "IT Equipment Return Form"}</span><br>
Ref: <b>${e(a.optString("id").takeLast(10))}</b><br>Date: <b>${e(dateTxt)}</b></td></tr></table>
<p class='sec'>1. ${if (outside) "Receiver" else "Employee"} details</p><table>
${row("Handed over to", htype + if (outside && comp.isNotBlank()) " - $comp" else "")}
${row(if (outside) "Receiver name" else "Employee name", user)}${row("Company", if (outside) comp else "METAC General")}
${row("Staff / company ID", a.optString("emp_id"))}${row("Job title", a.optString("job"))}
${if (outside) row("Return by", a.optString("return_due").ifBlank { "on request / end of project" }) else ""}
${row("Department / project", a.optString("dept").ifBlank { asset?.dept ?: "" })}${row("E-mail", a.optString("email").ifBlank { asset?.email ?: "" })}
${row("Mobile", a.optString("mobile"))}${row("Location / site", a.optString("location").ifBlank { asset?.location ?: "" })}</table>
<p class='sec'>2. Equipment details</p><table>
${row("Asset tag", (asset?.tag ?: a.optString("tag")).ifBlank { "(new - tag given by the laptop)" })}${row("Item type", asset?.type)}${row("Brand / model", "${asset?.brand ?: ""} ${asset?.model ?: ""}".trim())}
${row("Serial number", asset?.serial)}${row("Computer name", asset?.name)}${row("Condition", a.optString("condition").ifBlank { asset?.condition ?: "" })}
${row("Purchase date / warranty", "${asset?.purchase?.ifBlank { "-" } ?: "-"}  /  ${asset?.warranty?.ifBlank { "-" } ?: "-"}")}
${row("Accessories", a.optString("accessories").ifBlank { "-" })}</table>
<p class='sec'>3. Software / licences</p>$swHtml
${if (a.optString("note").isNotBlank()) "<p><b>Notes:</b> ${e(a.optString("note"))}</p>" else ""}
<p class='sec'>4. Terms</p><p style='font-size:9.5pt'>$terms</p>
<p class='sec'>5. Signatures</p>
<table><tr><th width='50%'>${(if (isHand) "Received by (" else "Returned by (") + (if (outside) htype.lowercase() else "employee") + ")"}</th>
<th>${if (isHand) "Issued by (IT Department)" else "Received by (IT Department)"}</th></tr>
<tr><td>Name: <b>${e(user)}</b><br>Signature:<br>${if (sig.isNotBlank()) "<img src='$sig' width='230'>" else "<br><br><br>"}<br>Date: ${e(dateTxt)}</td>
<td>Name: <b>Rehan Jamal</b>, IT Manager<br>Signature:<br><br><br><br><br>Date: ${e(dateTxt)}</td></tr></table>
<p style='font-size:8pt;color:#777;text-align:center'>METAC General - IT Department · made on the phone · official form number comes from the laptop SuperAI</p>
</body></html>"""
}

private var printView: WebView? = null      // keep it alive until printing is done

/** Android print screen: choose a printer or "Save as PDF", A4. */
fun printHtml(ctx: Context, html: String, name: String) {
    val wv = WebView(ctx)
    printView = wv
    wv.webViewClient = object : WebViewClient() {
        override fun onPageFinished(view: WebView, url: String?) {
            val pm = ctx.getSystemService(Context.PRINT_SERVICE) as PrintManager
            pm.print(name, view.createPrintDocumentAdapter(name),
                PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4)
                    .setColorMode(PrintAttributes.COLOR_MODE_COLOR).build())
        }
    }
    wv.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
}

// =============================================================== 🤝 handover / ↩ return on the phone
@Composable
fun HandoverSheet(vm: AppViewModel, asset0: LAsset?, returning: Boolean, onClose: () -> Unit) {
    val ctx = LocalContext.current
    val d = vm.laptop
    val today = remember { SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(Date()) }
    // device: one from the list (in stock) or a NEW one typed here
    var picked by remember { mutableStateOf(asset0) }
    var find by remember { mutableStateOf("") }
    var nType by remember { mutableStateOf("Laptop") }
    var nBrand by remember { mutableStateOf("") }
    var nModel by remember { mutableStateOf("") }
    var nSerial by remember { mutableStateOf("") }
    var nName by remember { mutableStateOf("") }
    val asset = picked ?: LAsset("", nType, nBrand, nModel, nSerial, nName, "In stock", "", "", "", "", "", "", "", "New", "")
    var user by remember { mutableStateOf(if (returning) (asset0?.user ?: "").removeSuffix(" ⏳") else "") }
    var empId by remember { mutableStateOf("") }
    var job by remember { mutableStateOf("") }
    var dept by remember { mutableStateOf(if (returning) asset0?.dept ?: "" else "") }
    var email by remember { mutableStateOf(if (returning) asset0?.email ?: "" else "") }
    var mobile by remember { mutableStateOf("") }
    var location by remember { mutableStateOf(asset0?.location ?: "") }
    var holder by remember { mutableStateOf("METAC Staff") }          // METAC Staff / Client / Consultant
    var company by remember { mutableStateOf("") }
    var returnDue by remember { mutableStateOf("") }
    var accessories by remember { mutableStateOf("") }
    var note by remember { mutableStateOf("") }
    var condition by remember { mutableStateOf("Good") }
    var date by remember { mutableStateOf(today) }
    val chosen = remember { mutableStateListOf<String>() }
    val sig = remember { SignatureState() }
    var suggest by remember { mutableStateOf(false) }
    var saved by remember { mutableStateOf<JSONObject?>(null) }
    BackHandler { onClose() }

    Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = onClose) { Text("← Back", color = FGold) }
            Text(if (returning) "↩ Return ${asset.tag}" else "🤝 Handover form", color = FGold,
                fontWeight = FontWeight.Bold, fontSize = 19.sp)
        }
        if (saved == null && !returning) {
            Text("1. Device", color = FText, fontWeight = FontWeight.SemiBold)
            if (picked != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${asset.tag} · ${asset.type} ${asset.brand} ${asset.model} · SN ${asset.serial}", color = FText,
                        fontSize = 14.sp, modifier = Modifier.weight(1f))
                    TextButton(onClick = { picked = null }) { Text("Change", color = FGold) }
                }
            } else {
                val stock = d?.assets.orEmpty().filter { it.status.startsWith("In stock") }
                if (stock.isNotEmpty()) {
                    OutlinedTextField(find, { find = it }, singleLine = true, modifier = Modifier.fillMaxWidth(),
                        label = { Text("Choose from stock (${stock.size}) - type tag / model / serial") })
                    stock.filter { find.isBlank() || it.matches(find) }.take(6).forEach { a ->
                        Text("📦 ${a.tag} · ${a.type} ${a.brand} ${a.model} · SN ${a.serial}", color = FGold, fontSize = 14.sp,
                            modifier = Modifier.fillMaxWidth().clickable { picked = a }.padding(vertical = 6.dp))
                    }
                    Text("…or a NEW device (not in the list yet):", color = FGrey, fontSize = 13.sp)
                } else Text("Type the device (it is added to the inventory too):", color = FGrey, fontSize = 13.sp)
                listOf("Laptop", "Desktop", "Monitor", "Mobile phone", "Tablet", "Printer", "Other").chunked(4).forEach { row ->
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        row.forEach { t -> if (nType == t) Button(onClick = { }) { Text(t, fontSize = 11.sp) }
                            else OutlinedButton(onClick = { nType = t }) { Text(t, fontSize = 11.sp) } }
                    }
                }
                OutlinedTextField(nBrand, { nBrand = it }, label = { Text("Brand (Dell, HP, Lenovo…)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(nModel, { nModel = it }, label = { Text("Model") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(nSerial, { nSerial = it }, label = { Text("Serial number *") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(nName, { nName = it }, label = { Text("Computer name (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            }
            Text("2. Hand over to", color = FText, fontWeight = FontWeight.SemiBold)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("METAC Staff", "Client", "Consultant").forEach { h ->
                    if (holder == h) Button(onClick = { }) { Text(h, fontSize = 12.sp) }
                    else OutlinedButton(onClick = { holder = h }) { Text(h, fontSize = 12.sp) }
                }
            }
            if (holder != "METAC Staff") {
                OutlinedTextField(company, { company = it }, label = { Text("$holder company *") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth())
                OutlinedTextField(returnDue, { returnDue = it }, label = { Text("Return by (yyyy-mm-dd)") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth())
            }
        } else Text("${asset.type} ${asset.brand} ${asset.model} · SN ${asset.serial}", color = FGrey, fontSize = 13.sp)
        if (saved != null) {
            val a = saved!!
            Text("✔ Saved. It goes to Google Drive and the laptop SuperAI adds it (with the signature) in about a minute " +
                "when the laptop is on. The official form number comes from the laptop.", color = FText)
            Button(onClick = { printHtml(ctx, formHtml(a, asset), "METAC_${a.optString("kind")}_${asset.tag.ifBlank { asset.serial }}") },
                modifier = Modifier.fillMaxWidth()) { Text("🖨 Print / Save PDF (A4)") }
            OutlinedButton(onClick = onClose, modifier = Modifier.fillMaxWidth()) { Text("Done") }
            return@Column
        }
        if (!returning) {
            Box {
                OutlinedTextField(user, { user = it; suggest = it.length >= 2 }, label = { Text(if (holder == "METAC Staff") "Employee name *" else "$holder person name *") },
                    singleLine = true, modifier = Modifier.fillMaxWidth())
                val matches = d?.people?.filter { it.name.contains(user, true) }?.take(6).orEmpty()
                DropdownMenu(expanded = suggest && matches.isNotEmpty(), onDismissRequest = { suggest = false }) {
                    matches.forEach { p ->
                        DropdownMenuItem(text = { Text("${p.name} · ${p.dept}") }, onClick = {
                            user = p.name; email = p.email; dept = p.dept; empId = p.empId; mobile = p.mobile; job = p.job
                            if (p.location.isNotBlank()) location = p.location
                            suggest = false
                        })
                    }
                }
            }
            OutlinedTextField(empId, { empId = it }, label = { Text("Employee ID") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(job, { job = it }, label = { Text("Job title") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(dept, { dept = it }, label = { Text("Department / project") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(email, { email = it }, label = { Text("E-mail") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth())
            OutlinedTextField(mobile, { mobile = it }, label = { Text("Mobile") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), modifier = Modifier.fillMaxWidth())
            OutlinedTextField(location, { location = it }, label = { Text("Location / site") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            if (!d?.software.isNullOrEmpty()) {
                Text("Software to give", color = FText, fontWeight = FontWeight.SemiBold)
                d!!.software.forEach { s ->
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().clickable {
                        if (s.name in chosen) chosen.remove(s.name) else chosen.add(s.name) }) {
                        Checkbox(checked = s.name in chosen, onCheckedChange = { if (it) chosen.add(s.name) else chosen.remove(s.name) })
                        Text(s.name + (if (s.seats > 0) "  (${s.seats - s.used} free)" else ""), color = FText, fontSize = 14.sp)
                    }
                }
            }
        } else {
            Text("From: $user", color = FText, fontWeight = FontWeight.SemiBold)
            Text("Condition", color = FText)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("Good", "Old", "Damaged", "New").forEach { c ->
                    if (condition == c) Button(onClick = { }) { Text(c) } else OutlinedButton(onClick = { condition = c }) { Text(c) }
                }
            }
        }
        OutlinedTextField(accessories, { accessories = it }, label = { Text("Accessories (charger, bag, mouse…)") },
            singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(date, { date = it }, label = { Text("Date (yyyy-mm-dd)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(note, { note = it }, label = { Text("Note") }, modifier = Modifier.fillMaxWidth())
        Text("✍ ${if (returning) "Employee" else user.ifBlank { "Employee" }} signs here", color = FText, fontWeight = FontWeight.SemiBold)
        SignaturePad(sig)
        Row { TextButton(onClick = { sig.clear() }) { Text("Clear signature", color = FGrey) } }
        Button(
            onClick = {
                val a = JSONObject().put("kind", if (returning) "return" else "handover").put("tag", asset.tag)
                if (picked == null && !returning) a.put("new_asset", JSONObject().put("type", nType).put("brand", nBrand.trim())
                    .put("model", nModel.trim()).put("serial", nSerial.trim()).put("name", nName.trim()).put("location", location.trim()))
                    .put("user", user.trim()).put("emp_id", empId.trim()).put("job", job.trim()).put("dept", dept.trim())
                    .put("email", email.trim()).put("mobile", mobile.trim()).put("location", location.trim())
                    .put("accessories", accessories.trim()).put("note", note.trim()).put("date", date.trim())
                    .put("condition", if (returning) condition else "")
                    .put("holder_type", if (returning) "" else holder)
                    .put("company", if (returning || holder == "METAC Staff") "" else company.trim())
                    .put("return_due", if (returning || holder == "METAC Staff") "" else returnDue.trim())
                    .put("software", JSONArray().apply { chosen.forEach { put(it) } })
                if (!sig.empty) a.put("signature", sig.toDataUri())
                vm.queueAction(a, "${if (returning) "Return" else "Handover"} ${asset.tag.ifBlank { "$nType ${nSerial.trim()}" }} ${user.trim()}")
                saved = a
            },
            enabled = returning || (user.isNotBlank() && (picked != null || nSerial.isNotBlank()) &&
                (holder == "METAC Staff" || company.isNotBlank())),
            modifier = Modifier.fillMaxWidth().height(52.dp),
        ) { Text(if (returning) "✔ Save return" else "✔ Save handover", fontSize = 16.sp) }
        if (sig.empty) Text("No signature? You can save without it and sign the printed paper.", color = FGrey, fontSize = 12.sp)
        if (!returning && user.isNotBlank() && picked == null && nSerial.isBlank())
            Text("Choose a device from stock or type the serial number of the new one.", color = FRed, fontSize = 12.sp)
    }
}

// =============================================================== ✏ ticket update on the phone
@Composable
fun TicketUpdateSheet(vm: AppViewModel, t: LTicket, onClose: () -> Unit) {
    var status by remember { mutableStateOf(t.status.removeSuffix(" ⏳")) }
    var assigned by remember { mutableStateOf(t.assigned) }
    var note by remember { mutableStateOf("") }
    var solution by remember { mutableStateOf(t.solution) }
    BackHandler { onClose() }
    Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = onClose) { Text("← Back", color = FGold) }
            Text("✏ Ticket #${t.id}", color = FGold, fontWeight = FontWeight.Bold, fontSize = 19.sp)
        }
        Text(t.subject, color = FText, fontWeight = FontWeight.SemiBold)
        Text("Status", color = FText)
        listOf("Open", "In progress", "Waiting for user", "Resolved", "Closed").chunked(3).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.forEach { s -> if (status == s) Button(onClick = { }) { Text(s, fontSize = 12.sp) }
                    else OutlinedButton(onClick = { status = s }) { Text(s, fontSize = 12.sp) } }
            }
        }
        OutlinedTextField(assigned, { assigned = it }, label = { Text("Assigned to (technician)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(note, { note = it }, label = { Text("Add a note") }, modifier = Modifier.fillMaxWidth())
        OutlinedButton(onClick = {
            vm.adviseTicket(t) { advice ->
                if (advice.isNotBlank()) {
                    solution = if (solution.isBlank()) advice else solution + "\n" + advice
                    if (status == "Open") status = "In progress"
                }
            }
        }, enabled = !vm.adviceBusy, modifier = Modifier.fillMaxWidth()) {
            Text(if (vm.adviceBusy) "🧠 Thinking…" else "🧠 AI advice (suggest cause + fix)", color = FGold)
        }
        OutlinedTextField(solution, { solution = it },
            label = { Text(if (status == "Resolved" || status == "Closed") "Solution (what fixed it)" else "Solution / AI advice") },
            modifier = Modifier.fillMaxWidth())
        Button(onClick = {
            vm.queueAction(JSONObject().put("kind", "ticket").put("ticket", t.id).put("status", status)
                .put("assigned", assigned.trim()).put("note", note.trim()).put("solution", solution.trim()), "Ticket #${t.id} $status")
            onClose()
        }, modifier = Modifier.fillMaxWidth().height(50.dp)) { Text("✔ Save (laptop updates in ~1 min)") }
    }
}

// =============================================================== ➕ new asset on the phone
@Composable
fun AddAssetSheet(vm: AppViewModel, onClose: () -> Unit) {
    val types = listOf("Laptop", "Desktop", "Monitor", "Mobile phone", "Tablet", "Printer", "Network", "Other")
    var type by remember { mutableStateOf("Laptop") }
    val f = remember { mutableStateListOf("", "", "", "", "", "", "") }   // brand, model, serial, computer, purchase, warranty, location
    val labels = listOf("Brand", "Model", "Serial number *", "Computer name", "Purchase date (yyyy-mm-dd)", "Warranty until (yyyy-mm-dd)", "Location")
    BackHandler { onClose() }
    Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = onClose) { Text("← Back", color = FGold) }
            Text("➕ New asset", color = FGold, fontWeight = FontWeight.Bold, fontSize = 19.sp)
        }
        types.chunked(4).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.forEach { t -> if (type == t) Button(onClick = { }) { Text(t, fontSize = 11.sp) }
                    else OutlinedButton(onClick = { type = t }) { Text(t, fontSize = 11.sp) } }
            }
        }
        labels.forEachIndexed { i, l ->
            OutlinedTextField(f[i], { f[i] = it }, label = { Text(l) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        }
        Button(onClick = {
            val fields = JSONObject().put("type", type).put("brand", f[0].trim()).put("model", f[1].trim()).put("serial", f[2].trim())
                .put("name", f[3].trim()).put("purchase", f[4].trim()).put("warranty", f[5].trim()).put("location", f[6].trim())
            vm.queueAction(JSONObject().put("kind", "asset").put("fields", fields), "New $type ${f[2].trim()}")
            onClose()
        }, enabled = f[2].isNotBlank(), modifier = Modifier.fillMaxWidth().height(50.dp)) { Text("✔ Add (stock)") }
        Text("The laptop gives it an asset tag (e.g. MET-LT-031) when it adds it.", color = FGrey, fontSize = 12.sp)
    }
}

@Composable
fun PendingBar(vm: AppViewModel) {
    if (vm.actions.isEmpty()) return
    Text("⏳ ${vm.actions.size} change(s) from the phone waiting for the laptop: " +
        vm.actions.takeLast(3).joinToString("; ") { it.optString("label") }, color = Color(0xFFF08C00), fontSize = 12.sp,
        modifier = Modifier.padding(10.dp, 2.dp))
}
