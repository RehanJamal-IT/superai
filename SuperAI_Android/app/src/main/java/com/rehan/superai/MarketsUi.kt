package com.rehan.superai

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Markets screen pieces in the "Pro Terminal" look (design A). */
object MUi {
    val Bg = Color(0xFF0E1116)
    val Panel = Color(0xFF161B22)
    val Line = Color(0xFF232A33)
    val Chip = Color(0xFF1F252E)
    val Cell = Color(0xFF1B2129)
    val Text = Color(0xFFE6EAF0)
    val Muted = Color(0xFF8B95A5)
    val Soft = Color(0xFFB8C0CC)
    val Gold = Color(0xFFE0A526)
    val Up = Color(0xFF3FB37F)
    val Down = Color(0xFFF2555A)
    val Mono = FontFamily.Monospace
}

private data class Tone(val bg: Color, val border: Color, val ring: Color, val label: Color, val sub: Color)

private fun tone(state: String) = when (state) {
    "blocked" -> Tone(Color(0xFF2E1214), Color(0xFF6A2226), Color(0xFFF2555A), Color(0xFFFF9A9E), Color(0xFFE3B5B7))
    "soon" -> Tone(Color(0xFF2A1E0B), Color(0xFF5A3E10), Color(0xFFF0A93B), Color(0xFFF7C778), Color(0xFFD9C7A6))
    else -> Tone(Color(0xFF12231C), Color(0xFF1F4A3A), Color(0xFF3FB37F), Color(0xFF7FD8AE), Color(0xFFA9BDB4))
}

/** "Can I trade now?" + "Next big news" side by side, impact line below. */
@Composable
fun TradeNowRow(st: Briefing.TradeStatus, urdu: Boolean) {
    val t = tone(st.state)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            Modifier.weight(1f).background(t.bg, RoundedCornerShape(14.dp)).border(1.dp, t.border, RoundedCornerShape(14.dp))
                .padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(Modifier.size(40.dp).border(4.dp, t.ring, CircleShape), contentAlignment = Alignment.Center) {
                Text(if (st.state == "clear") "✓" else "!", color = t.ring, fontWeight = FontWeight.Bold, fontSize = 18.sp)
            }
            Spacer(Modifier.width(10.dp))
            Column {
                Text(if (urdu) "کیا ابھی ٹریڈ کروں؟" else "CAN I TRADE NOW?", color = t.label, fontSize = 10.sp,
                    fontWeight = FontWeight.SemiBold, letterSpacing = 0.5.sp)
                Text(st.title, color = MUi.Text, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                Text(st.sub, color = t.sub, fontSize = 11.5.sp, lineHeight = 15.sp)
            }
        }
        Column(
            Modifier.weight(1.25f).background(Color(0xFF2A1E0B), RoundedCornerShape(14.dp))
                .border(1.dp, Color(0xFF5A3E10), RoundedCornerShape(14.dp)).padding(10.dp)
        ) {
            Text((if (urdu) "اگلی بڑی خبر · " else "NEXT BIG NEWS · ") + st.nextWhen, color = Color(0xFFF0A93B), fontSize = 10.sp,
                fontWeight = FontWeight.SemiBold, letterSpacing = 0.5.sp)
            Text(st.nextTitle, color = Color(0xFFF7C778), fontSize = 13.sp, fontWeight = FontWeight.Bold, lineHeight = 17.sp,
                modifier = Modifier.padding(top = 2.dp))
            if (st.nextSub.isNotBlank()) Text(st.nextSub, color = Color(0xFFD9C7A6), fontSize = 11.5.sp, lineHeight = 15.sp)
        }
    }
    if (st.impact.isNotBlank()) Text(st.impact, color = Color(0xFFA99B83), fontSize = 11.5.sp, lineHeight = 16.sp,
        modifier = Modifier.padding(top = 6.dp))
}

/** Pill tabs: Main · Silver · Wheat. */
@Composable
fun SymbolTabs(tabs: List<String>, selected: Int, onSelect: (Int) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        tabs.forEachIndexed { i, label ->
            val on = i == selected
            Box(
                Modifier.height(36.dp).widthIn(min = 64.dp)
                    .background(if (on) MUi.Gold else MUi.Panel, RoundedCornerShape(18.dp))
                    .border(1.dp, if (on) MUi.Gold else Color(0xFF2A313B), RoundedCornerShape(18.dp))
                    .clickable { onSelect(i) }.padding(horizontal = 14.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(label, color = if (on) Color(0xFF1A1306) else MUi.Soft, fontSize = 13.sp,
                    fontWeight = if (on) FontWeight.Bold else FontWeight.SemiBold)
            }
        }
    }
}

@Composable
private fun MiniSpark(values: List<Double>, color: Color) {
    Canvas(Modifier.width(120.dp).height(30.dp)) {
        if (values.size < 3) return@Canvas
        val mn = values.minOrNull() ?: 0.0
        val mx = values.maxOrNull() ?: 1.0
        val span = if (mx - mn == 0.0) 1.0 else mx - mn
        val path = Path()
        values.forEachIndexed { i, v ->
            val x = size.width * i / (values.size - 1)
            val y = (size.height * (1 - (v - mn) / span)).toFloat()
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, color, style = Stroke(width = 4f))
        drawCircle(color, 5f, Offset(size.width, (size.height * (1 - (values.last() - mn) / span)).toFloat()))
    }
}

private fun shortTrend(t: String) = when (t) {
    "STRONG UP" -> "UP+"; "STRONG DOWN" -> "DOWN+"; "SIDEWAYS" -> "SIDE"; else -> t
}

@Composable
private fun Chip(text: String) {
    Text(text, color = MUi.Soft, fontSize = 11.sp,
        modifier = Modifier.background(MUi.Chip, RoundedCornerShape(6.dp)).padding(horizontal = 7.dp, vertical = 3.dp))
}

@Composable
private fun Cell(label: String, value: String, modifier: Modifier) {
    Column(modifier.background(MUi.Cell, RoundedCornerShape(8.dp)).padding(horizontal = 8.dp, vertical = 6.dp)) {
        Text(label, color = MUi.Muted, fontSize = 10.5.sp)
        Text(value, color = MUi.Text, fontSize = 13.sp, fontFamily = MUi.Mono, maxLines = 1)
    }
}

/** One timeframe: label + arrow + word, coloured (green up, red down, grey sideways). */
@Composable
private fun TrendCell(label: String, trend: String, modifier: Modifier) {
    val (arrow, word, color) = when {
        trend.contains("UP") -> Triple("▲", if (trend.startsWith("STRONG")) "UP+" else "UP", MUi.Up)
        trend.contains("DOWN") -> Triple("▼", if (trend.startsWith("STRONG")) "DOWN+" else "DOWN", MUi.Down)
        trend == "SIDEWAYS" -> Triple("◆", "SIDE", MUi.Muted)
        else -> Triple("·", "…", MUi.Muted)
    }
    Column(modifier.background(MUi.Cell, RoundedCornerShape(8.dp)).padding(horizontal = 6.dp, vertical = 5.dp),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Text(label, color = MUi.Muted, fontSize = 10.5.sp)
        Text("$arrow $word", color = color, fontSize = 12.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    }
}

/** One symbol card (design A). Tap = Plan / Alert / Ask AI. */
@Composable
fun ProQuoteCard(s: Sym, q: Quote?, a: Analysis?, o: Market.Outlook?, plan: Plan?, news: Pair<Boolean, String>?,
                 onClick: () -> Unit) {
    Column(
        Modifier.fillMaxWidth().background(MUi.Panel, RoundedCornerShape(14.dp)).border(1.dp, MUi.Line, RoundedCornerShape(14.dp))
            .clickable { onClick() }.padding(12.dp)
    ) {
        if (news != null) {
            Text(news.second.substringBefore("\n"), color = if (news.first) Color(0xFFFF9A9E) else Color(0xFFF7C778),
                fontSize = 12.sp, fontWeight = FontWeight.SemiBold, lineHeight = 16.sp,
                modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp)
                    .background(if (news.first) Color(0xFF3A1618) else Color(0xFF2A1E0B), RoundedCornerShape(8.dp))
                    .padding(horizontal = 10.dp, vertical = 7.dp))
        }
        val chgColor = if ((q?.changePct ?: 0.0) >= 0) MUi.Up else MUi.Down
        Row(verticalAlignment = Alignment.Bottom) {
            Text(s.name, color = MUi.Text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
            Text(if (q != null) Market.fmt(q.price, s.digits) else "…", color = MUi.Text, fontSize = 19.sp,
                fontWeight = FontWeight.SemiBold, fontFamily = MUi.Mono)
            Spacer(Modifier.width(8.dp))
            if (q != null) Text("%+.2f%%".format(q.changePct), color = chgColor, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold,
                fontFamily = MUi.Mono)
        }
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 6.dp)) {
            MiniSpark(q?.spark ?: emptyList(), chgColor)
            Spacer(Modifier.width(10.dp))
            if (a != null) Chip("RSI ${"%.0f".format(a.rsi)}")
        }
        if (a != null) Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 8.dp)) {
            TrendCell("5m", a.trendM5, Modifier.weight(1f))
            TrendCell("15m", a.trendM15, Modifier.weight(1f))
            TrendCell("1H", a.trendH1, Modifier.weight(1f))
            TrendCell("1D", a.trendD1, Modifier.weight(1f))
        }
        if (a != null) Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 10.dp)) {
            Cell("Support", Market.fmt(a.support, s.digits), Modifier.weight(1f))
            Cell("Resistance", Market.fmt(a.resistance, s.digits), Modifier.weight(1f))
            Cell("Today range", "${Market.fmt(a.dayLow, if (s.digits > 3) 3 else 0)}–${Market.fmt(a.dayHigh, if (s.digits > 3) 3 else 0)}",
                Modifier.weight(1f))
        }
        plan?.setups?.firstOrNull()?.let { x ->
            Text("${x.order} ${Market.fmt(x.entry, s.digits)}  ·  SL ${Market.fmt(x.sl, s.digits)}  ·  TP ${Market.fmt(x.tp1, s.digits)}" +
                (x.lots?.let { "  ·  lot ${"%.2f".format(it)}" } ?: "  ·  lot: set balance in Settings"),
                color = MUi.Soft, fontSize = 12.sp, fontFamily = MUi.Mono, lineHeight = 16.sp, modifier = Modifier.padding(top = 8.dp))
        }
        Box(Modifier.fillMaxWidth().padding(top = 8.dp).height(1.dp).background(MUi.Line))
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
            val tag = when (o?.direction) { "UP" -> "BUY"; "DOWN" -> "SELL"; null -> "…"; else -> "WAIT" }
            val (tbg, tfg) = when (tag) {
                "SELL" -> Color(0xFF3A1618) to Color(0xFFFF8A8E)
                "BUY" -> Color(0xFF123222) to Color(0xFF6FD6A4)
                else -> Color(0xFF2E2610) to Color(0xFFF3C04F)
            }
            Text(tag, color = tfg, fontSize = 11.sp, fontWeight = FontWeight.Bold,
                modifier = Modifier.background(tbg, RoundedCornerShape(6.dp)).padding(horizontal = 8.dp, vertical = 3.dp))
            Spacer(Modifier.width(8.dp))
            val note = buildString {
                if (o != null) append("Outlook ${o.direction} ${o.confidence}%")
                if (plan != null) append(" · plan ${plan.verdict}")
                if (news?.first == true) append(" (news)")
                if (isEmpty()) append("Calculating… (about 1 minute)")
            }
            Text(note, color = MUi.Muted, fontSize = 12.sp, modifier = Modifier.weight(1f))
            Text("›", color = MUi.Muted, fontSize = 18.sp)
        }
    }
}

/** "News this week" list. */
@Composable
fun NewsWeek(items: List<Briefing.WeekItem>, urdu: Boolean, loading: Boolean) {
    Row(verticalAlignment = Alignment.Bottom, modifier = Modifier.padding(top = 4.dp)) {
        Text(if (urdu) "اس ہفتے کی خبریں" else "News this week", color = MUi.Text, fontSize = 14.sp, fontWeight = FontWeight.Bold,
            modifier = Modifier.weight(1f))
        Text(if (urdu) "دبئی وقت" else "Dubai time", color = MUi.Muted, fontSize = 11.5.sp)
    }
    if (items.isEmpty()) Text(if (loading) "Loading calendar…" else if (urdu) "اس ہفتے کوئی بڑی خبر نہیں" else "No big news this week.",
        color = MUi.Muted, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
    items.forEach { w ->
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth().padding(top = 6.dp).background(MUi.Panel, RoundedCornerShape(10.dp))
                .border(1.dp, MUi.Line, RoundedCornerShape(10.dp)).padding(horizontal = 10.dp, vertical = 8.dp),
        ) {
            val dot = if (w.past) Color(0xFF4A515C) else if (w.e.impact == "High") MUi.Down else Color(0xFFF0A93B)
            Box(Modifier.size(9.dp).background(dot, CircleShape))
            Spacer(Modifier.width(10.dp))
            Text(w.whenText, color = if (w.past) MUi.Muted else MUi.Soft, fontSize = 11.5.sp, fontFamily = MUi.Mono,
                modifier = Modifier.width(78.dp))
            Text("${w.e.country} ${w.e.title}", color = if (w.past) MUi.Muted else MUi.Text, fontSize = 12.5.sp,
                modifier = Modifier.weight(1f))
            Text(w.hits, color = MUi.Muted, fontSize = 11.sp)
        }
    }
}
