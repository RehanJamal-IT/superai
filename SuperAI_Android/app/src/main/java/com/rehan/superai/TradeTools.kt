package com.rehan.superai

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.util.Locale
import kotlin.math.abs

// =====================================================================================================
// 🕐 Market sessions (Dubai time) - Tokyo, London, New York, with daylight saving handled by java.time
// =====================================================================================================
object Sessions {
    data class S(val name: String, val startH: Double, val endH: Double, val color: Color)

    private fun dubaiHour(zone: String, h: Int, day: LocalDate): Double {
        val z = ZonedDateTime.of(day, LocalTime.of(h, 0), ZoneId.of(zone)).withZoneSameInstant(Market.DUBAI)
        return z.hour + z.minute / 60.0
    }

    fun today(now: Long = System.currentTimeMillis()): List<S> {
        val d = Instant.ofEpochMilli(now).atZone(Market.DUBAI).toLocalDate()
        return listOf(
            S("Tokyo", dubaiHour("Asia/Tokyo", 9, d), dubaiHour("Asia/Tokyo", 18, d), Color(0xFF5B6475)),
            S("London", dubaiHour("Europe/London", 8, d), dubaiHour("Europe/London", 17, d), Color(0xFF3D7BFF)),
            S("New York", dubaiHour("America/New_York", 8, d), dubaiHour("America/New_York", 17, d), Color(0xFFE0A526)),
        )
    }

    private fun f(h: Double) = "%02d:%02d".format(Locale.ROOT, (h.toInt() + 24) % 24, ((h - h.toInt()) * 60).toInt())

    /** One-line advice for right now. */
    fun advice(now: Long, urdu: Boolean): String {
        val t = Instant.ofEpochMilli(now).atZone(Market.DUBAI).let { it.hour + it.minute / 60.0 }
        val ss = today(now)
        val lon = ss[1]; val ny = ss[2]
        fun inS(s: S): Boolean = if (s.endH > s.startH) t >= s.startH && t < s.endH else t >= s.startH || t < s.endH
        val open = ss.filter { inS(it) }.map { it.name }
        val overlap = "${f(ny.startH)}–${f(lon.endH)}"
        return if (urdu) when {
            inS(lon) && inS(ny) -> "ابھی London اور New York دونوں کھلے ہیں، دن کا سب سے اچھا وقت (${overlap})"
            open.isEmpty() -> "ابھی بڑی مارکیٹیں بند یا سست ہیں، اسپریڈ زیادہ ہو سکتا ہے۔ بہترین وقت $overlap"
            else -> "ابھی کھلا: ${open.joinToString(", ")}۔ بہترین وقت $overlap (London + New York)"
        } else when {
            inS(lon) && inS(ny) -> "London and New York both open now - best hours of the day ($overlap)"
            open.isEmpty() -> "Big markets closed or slow now - spreads can be wide. Best hours $overlap"
            else -> "Open now: ${open.joinToString(", ")}. Best hours $overlap (London + New York)"
        }
    }
}

@Composable
fun SessionStrip(now: Long, urdu: Boolean) {
    val ss = Sessions.today(now)
    val t = Instant.ofEpochMilli(now).atZone(Market.DUBAI).let { it.hour + it.minute / 60.0 }
    Column(Modifier.fillMaxWidth().background(MUi.Panel, RoundedCornerShape(14.dp)).border(1.dp, MUi.Line, RoundedCornerShape(14.dp))
        .padding(12.dp)) {
        Text(if (urdu) "مارکیٹ سیشن (دبئی وقت)" else "Market sessions (Dubai time)", color = MUi.Text, fontSize = 13.sp,
            fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        BoxWithConstraints(Modifier.fillMaxWidth().height(40.dp)) {
            val w = maxWidth
            ss.forEachIndexed { i, s ->
                val parts = if (s.endH > s.startH) listOf(s.startH to s.endH) else listOf(s.startH to 24.0, 0.0 to s.endH)
                parts.forEach { (a, b) ->
                    Box(Modifier.offset(x = w * (a / 24.0).toFloat(), y = (i * 13).dp).width(w * ((b - a) / 24.0).toFloat())
                        .height(9.dp).background(s.color, RoundedCornerShape(4.dp)))
                }
            }
            Box(Modifier.offset(x = w * (t / 24.0).toFloat()).width(2.dp).fillMaxHeight().background(Color.White))
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            listOf("00", "06", "12", "18", "24").forEach { Text(it, color = MUi.Muted, fontSize = 10.sp, fontFamily = MUi.Mono) }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.padding(top = 6.dp)) {
            ss.forEach { s ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(9.dp).background(s.color, RoundedCornerShape(2.dp)))
                    Spacer(Modifier.width(4.dp))
                    Text(s.name, color = MUi.Soft, fontSize = 11.sp)
                }
            }
        }
        Text(Sessions.advice(now, urdu), color = MUi.Soft, fontSize = 12.sp, lineHeight = 16.sp, modifier = Modifier.padding(top = 6.dp))
    }
}

// =====================================================================================================
// 📓 Trade journal - every trade with reason, stop-loss, result; weekly stats; AI review
// =====================================================================================================
data class JTrade(val id: Long, val key: String, val side: String, val lots: Double, val entry: Double, val sl: Double,
                  val tp: Double, val reason: String, val opened: Long, val exit: Double? = null, val closed: Long? = null,
                  val note: String = "")

object Journal {
    val trades = mutableStateListOf<JTrade>()
    private var loaded = false
    private fun file(ctx: Context) = File(ctx.filesDir, "journal.json")

    fun load(ctx: Context) {
        if (loaded) return
        loaded = true
        try {
            val a = JSONArray(file(ctx).takeIf { it.exists() }?.readText() ?: "[]")
            for (i in 0 until a.length()) {
                val o = a.getJSONObject(i)
                trades += JTrade(o.getLong("id"), o.getString("key"), o.getString("side"), o.getDouble("lots"),
                    o.getDouble("entry"), o.optDouble("sl", 0.0), o.optDouble("tp", 0.0), o.optString("reason"),
                    o.getLong("opened"), if (o.has("exit")) o.getDouble("exit") else null,
                    if (o.has("closed")) o.getLong("closed") else null, o.optString("note"))
            }
        } catch (_: Exception) { }
    }

    private fun save(ctx: Context) {
        val a = JSONArray()
        trades.takeLast(2000).forEach { t ->
            val o = JSONObject().put("id", t.id).put("key", t.key).put("side", t.side).put("lots", t.lots).put("entry", t.entry)
                .put("sl", t.sl).put("tp", t.tp).put("reason", t.reason).put("opened", t.opened).put("note", t.note)
            t.exit?.let { o.put("exit", it) }; t.closed?.let { o.put("closed", it) }
            a.put(o)
        }
        val tmp = File(ctx.filesDir, "journal.json.tmp"); tmp.writeText(a.toString()); tmp.renameTo(file(ctx))
    }

    fun add(ctx: Context, t: JTrade) { trades += t; save(ctx) }
    fun close(ctx: Context, id: Long, exit: Double, note: String) {
        val i = trades.indexOfFirst { it.id == id }; if (i < 0) return
        trades[i] = trades[i].copy(exit = exit, closed = System.currentTimeMillis(), note = note); save(ctx)
    }
    fun delete(ctx: Context, id: Long) { trades.removeAll { it.id == id }; save(ctx) }

    /** Contract size per 1 lot (Pepperstone standard): EUR/USD 100,000; gold 100 oz; silver 5,000 oz. */
    private fun contract(key: String) = when (key) { "EURUSD" -> 100_000.0; "GOLD" -> 100.0; "SILVER" -> 5_000.0; else -> 0.0 }

    fun pnl(t: JTrade): Double? {
        val x = t.exit ?: return null
        val c = contract(t.key); if (c == 0.0) return null
        return (if (t.side == "BUY") x - t.entry else t.entry - x) * c * t.lots
    }

    /** Result in R (1R = the distance to the stop-loss). */
    fun r(t: JTrade): Double? {
        val x = t.exit ?: return null
        if (t.sl == 0.0 || t.sl == t.entry) return null
        return (if (t.side == "BUY") x - t.entry else t.entry - x) / abs(t.entry - t.sl)
    }

    data class Stats(val n: Int, val wins: Int, val pnl: Double, val avgR: Double?, val noSl: Int)

    fun stats(days: Int = 7, now: Long = System.currentTimeMillis()): Stats {
        val c = trades.filter { it.closed != null && it.closed > now - days * 86_400_000L }
        val wins = c.count { (pnl(it) ?: r(it) ?: 0.0) > 0 }
        val rs = c.mapNotNull { r(it) }
        return Stats(c.size, wins, c.sumOf { pnl(it) ?: 0.0 }, if (rs.isEmpty()) null else rs.average(), c.count { it.sl == 0.0 })
    }

    /** Text for the AI weekly review. */
    fun reviewPrompt(): String = buildString {
        val s = stats(7)
        append("Review my trading journal for the last 7 days like a strict but kind trading coach. ")
        append("Find my mistakes and patterns (symbols, Dubai hours, trades without stop-loss, trades near news, reasons), ")
        append("tell me what to STOP doing and what to KEEP doing, in simple words. ")
        append("Summary: ${s.n} closed trades, ${s.wins} wins, P/L ${"%.2f".format(s.pnl)} USD")
        s.avgR?.let { append(", average ${"%.2f".format(it)} R") }
        append(".\nTrades (newest first):\n")
        trades.filter { it.opened > System.currentTimeMillis() - 7 * 86_400_000L }.sortedByDescending { it.opened }.take(40).forEach { t ->
            val sym = Market.SYMBOLS.firstOrNull { it.key == t.key }
            append("- ${Market.dubai(t.opened)} ${t.side} ${sym?.name ?: t.key} ${t.lots} lot @ ${t.entry}, SL ${if (t.sl == 0.0) "NONE" else t.sl}, ")
            append("TP ${if (t.tp == 0.0) "-" else t.tp}; reason: ${t.reason.ifBlank { "-" }}; ")
            append(if (t.exit == null) "still open" else "closed @ ${t.exit} (${pnl(t)?.let { "%.2f USD".format(it) } ?: r(t)?.let { "%.2f R".format(it) } ?: "-"})")
            if (t.note.isNotBlank()) append("; note: ${t.note}")
            append("\n")
        }
    }
}

@Composable
private fun StatBox(label: String, value: String, color: Color, modifier: Modifier) {
    Column(modifier.background(MUi.Cell, RoundedCornerShape(8.dp)).padding(horizontal = 8.dp, vertical = 6.dp)) {
        Text(label, color = MUi.Muted, fontSize = 10.5.sp)
        Text(value, color = color, fontSize = 14.sp, fontWeight = FontWeight.Bold, fontFamily = MUi.Mono)
    }
}

/** 📓 Journal block for the Markets screen. `prefill` opens the add dialog filled from a trade plan. */
@Composable
fun JournalSection(vm: AppViewModel, prefill: JTrade?, onPrefillUsed: () -> Unit) {
    val ctx = LocalContext.current
    remember { Journal.load(ctx); 0 }
    val urdu = vm.briefUrdu
    var adding by remember { mutableStateOf<JTrade?>(null) }
    var closing by remember { mutableStateOf<JTrade?>(null) }
    androidx.compose.runtime.LaunchedEffect(prefill) { if (prefill != null) { adding = prefill; onPrefillUsed() } }

    Column(Modifier.fillMaxWidth().background(MUi.Panel, RoundedCornerShape(14.dp)).border(1.dp, MUi.Line, RoundedCornerShape(14.dp))
        .padding(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(if (urdu) "📓 میری ٹریڈز (جرنل)" else "📓 My trades (journal)", color = MUi.Text, fontSize = 14.sp,
                fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton(onClick = {
                adding = JTrade(System.currentTimeMillis(), "EURUSD", "BUY", 0.01, vm.quotes["EURUSD"]?.price ?: 0.0, 0.0, 0.0, "",
                    System.currentTimeMillis())
            }) { Text(if (urdu) "+ ٹریڈ" else "+ Add", color = MUi.Gold) }
        }
        val s = Journal.stats(7)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 4.dp)) {
            StatBox(if (urdu) "7 دن" else "7 days", "${s.n}", MUi.Text, Modifier.weight(1f))
            StatBox(if (urdu) "جیت" else "Win rate", if (s.n == 0) "-" else "${s.wins * 100 / s.n}%",
                if (s.n > 0 && s.wins * 2 >= s.n) MUi.Up else MUi.Text, Modifier.weight(1f))
            StatBox("P/L", if (s.n == 0) "-" else "%+.2f$".format(s.pnl), if (s.pnl >= 0) MUi.Up else MUi.Down, Modifier.weight(1f))
            StatBox(if (urdu) "اوسط" else "Avg", s.avgR?.let { "%+.1fR".format(it) } ?: "-", MUi.Soft, Modifier.weight(1f))
        }
        if (s.noSl > 0) Text((if (urdu) "⚠ ${s.noSl} ٹریڈز بغیر اسٹاپ لاس کے" else "⚠ ${s.noSl} trades had no stop-loss"),
            color = Color(0xFFF7C778), fontSize = 12.sp, modifier = Modifier.padding(top = 6.dp))
        val list = Journal.trades.sortedWith(compareBy<JTrade> { it.exit != null }.thenByDescending { it.opened }).take(6)
        if (list.isEmpty()) Text(if (urdu) "ابھی کوئی ٹریڈ نہیں۔ ہر ٹریڈ یہاں لکھیں، ایک ہفتے بعد پتہ چلے گا کیا کام کر رہا ہے۔"
            else "No trades yet. Log every trade here - after a week you will see what really works.",
            color = MUi.Muted, fontSize = 12.sp, lineHeight = 16.sp, modifier = Modifier.padding(top = 8.dp))
        list.forEach { t ->
            val sym = Market.SYMBOLS.firstOrNull { it.key == t.key }
            val d = sym?.digits ?: 2
            val res = Journal.pnl(t)
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().padding(top = 8.dp)
                .background(MUi.Cell, RoundedCornerShape(8.dp)).clickable { if (t.exit == null) closing = t }.padding(8.dp)) {
                Text(t.side, color = if (t.side == "BUY") MUi.Up else MUi.Down, fontSize = 11.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.width(36.dp))
                Column(Modifier.weight(1f)) {
                    Text("${sym?.name?.substringBefore(" (") ?: t.key} ${t.lots} @ ${Market.fmt(t.entry, d)}", color = MUi.Text, fontSize = 12.5.sp)
                    Text(Market.dubai(t.opened) + if (t.sl == 0.0) "  ·  no SL!" else "  ·  SL ${Market.fmt(t.sl, d)}",
                        color = if (t.sl == 0.0) Color(0xFFF7C778) else MUi.Muted, fontSize = 11.sp)
                }
                Text(
                    when {
                        t.exit == null -> if (urdu) "کھلی ›" else "open ›"
                        res != null -> "%+.2f$".format(res)
                        else -> Journal.r(t)?.let { "%+.1fR".format(it) } ?: "closed"
                    },
                    color = when { t.exit == null -> MUi.Gold; (res ?: Journal.r(t) ?: 0.0) >= 0 -> MUi.Up; else -> MUi.Down },
                    fontSize = 12.5.sp, fontWeight = FontWeight.Bold, fontFamily = MUi.Mono)
            }
        }
        if (Journal.trades.isNotEmpty()) OutlinedButton(onClick = { vm.tab = 0; vm.send(Journal.reviewPrompt()) },
            modifier = Modifier.fillMaxWidth().padding(top = 10.dp)) {
            Text(if (urdu) "🧠 میرے ہفتے کا جائزہ (AI)" else "🧠 AI review of my week", color = MUi.Text)
        }
    }

    adding?.let { t0 -> AddTradeDialog(vm, t0, onDone = { adding = null }) }
    closing?.let { t -> CloseTradeDialog(vm, t, onDone = { closing = null }) }
}

@Composable
private fun AddTradeDialog(vm: AppViewModel, t0: JTrade, onDone: () -> Unit) {
    val ctx = LocalContext.current
    var key by remember { mutableStateOf(t0.key) }
    var side by remember { mutableStateOf(t0.side) }
    var lots by remember { mutableStateOf(t0.lots.toString()) }
    val d0 = Market.SYMBOLS.firstOrNull { it.key == t0.key }?.digits ?: 2
    var entry by remember { mutableStateOf(if (t0.entry > 0) Market.fmt(t0.entry, d0) else "") }
    var sl by remember { mutableStateOf(if (t0.sl > 0) Market.fmt(t0.sl, d0) else "") }
    var tp by remember { mutableStateOf(if (t0.tp > 0) Market.fmt(t0.tp, d0) else "") }
    var reason by remember { mutableStateOf(t0.reason) }
    AlertDialog(
        onDismissRequest = onDone,
        title = { Text("📓 Log a trade") },
        confirmButton = {
            TextButton(onClick = {
                val e = entry.replace(",", "").toDoubleOrNull()
                if (e != null) Journal.add(ctx, JTrade(System.currentTimeMillis(), key, side, lots.toDoubleOrNull() ?: 0.01, e,
                    sl.replace(",", "").toDoubleOrNull() ?: 0.0, tp.replace(",", "").toDoubleOrNull() ?: 0.0, reason, System.currentTimeMillis()))
                onDone()
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDone) { Text("Cancel") } },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Market.SYMBOLS.forEach { s ->
                        val on = s.key == key
                        Text(s.name.substringBefore(" ("), fontSize = 12.sp, color = if (on) Color.Black else MUi.Soft,
                            modifier = Modifier.background(if (on) MUi.Gold else MUi.Cell, RoundedCornerShape(12.dp))
                                .clickable { key = s.key; vm.quotes[s.key]?.let { q -> entry = Market.fmt(q.price, s.digits) } }
                                .padding(horizontal = 10.dp, vertical = 6.dp))
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                    listOf("BUY", "SELL").forEach { x ->
                        Button(onClick = { side = x }, colors = ButtonDefaults.buttonColors(
                            containerColor = if (side == x) (if (x == "BUY") MUi.Up else MUi.Down) else MUi.Cell)) { Text(x) }
                    }
                }
                OutlinedTextField(lots, { lots = it }, label = { Text("Lots") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                OutlinedTextField(entry, { entry = it }, label = { Text("Entry price") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                OutlinedTextField(sl, { sl = it }, label = { Text("Stop-loss (always set one!)") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                OutlinedTextField(tp, { tp = it }, label = { Text("Take-profit") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                OutlinedTextField(reason, { reason = it }, label = { Text("Why this trade?") })
            }
        },
    )
}

@Composable
private fun CloseTradeDialog(vm: AppViewModel, t: JTrade, onDone: () -> Unit) {
    val ctx = LocalContext.current
    val s = Market.SYMBOLS.firstOrNull { it.key == t.key }
    var exit by remember { mutableStateOf(vm.quotes[t.key]?.let { Market.fmt(it.price, s?.digits ?: 2) } ?: "") }
    var note by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDone,
        title = { Text("Close ${t.side} ${s?.name ?: t.key}") },
        confirmButton = {
            TextButton(onClick = {
                exit.replace(",", "").toDoubleOrNull()?.let { Journal.close(ctx, t.id, it, note) }
                onDone()
            }) { Text("Close trade") }
        },
        dismissButton = {
            Row {
                TextButton(onClick = { Journal.delete(ctx, t.id); onDone() }) { Text("Delete", color = MUi.Down) }
                TextButton(onClick = onDone) { Text("Cancel") }
            }
        },
        text = {
            Column {
                Text("Entry ${Market.fmt(t.entry, s?.digits ?: 2)} · ${t.lots} lot", color = MUi.Muted, fontSize = 12.sp)
                OutlinedTextField(exit, { exit = it }, label = { Text("Exit price") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                OutlinedTextField(note, { note = it }, label = { Text("What did you learn? (optional)") })
            }
        },
    )
}
