package com.rehan.superai

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.Locale

/**
 * 🔊 Read answers aloud with the phone's own voice (Android Text-to-Speech, works offline once the voice is
 * downloaded). Play / Pause / Resume / Stop for every answer. Urdu answers use the Urdu voice
 * (Settings > System > Languages > Text-to-speech > Google > install Urdu).
 * Android TTS has no real pause: we read sentence by sentence and continue from the sentence where you paused.
 */
object Speech {
    private var tts: TextToSpeech? = null
    private var ready = false
    private var waiting: (() -> Unit)? = null
    private val main = Handler(Looper.getMainLooper())
    private var parts: List<String> = emptyList()
    private var index = 0
    private var session = 0                    // ignore callbacks from an old reading

    var current by mutableStateOf<Long?>(null)  // which answer (ChatMsg.time)
        private set
    var state by mutableStateOf("idle")         // idle / speaking / paused
        private set
    var note by mutableStateOf("")
        private set

    fun init(ctx: Context) {
        if (tts != null) return
        tts = TextToSpeech(ctx.applicationContext) { st ->
            ready = st == TextToSpeech.SUCCESS
            if (!ready) note = "This phone has no text-to-speech voice (install 'Speech Services by Google')."
            waiting?.let { w -> waiting = null; main.post(w) }
        }.apply {
            setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(id: String) {
                    val (s, i) = parse(id) ?: return
                    if (s == session) main.post { index = i }
                }
                override fun onDone(id: String) {
                    val (s, i) = parse(id) ?: return
                    if (s == session && i >= parts.lastIndex) main.post { if (state == "speaking") finish() }
                }
                @Deprecated("old API")
                override fun onError(id: String) { main.post { if (state == "speaking") finish() } }
            })
        }
    }

    private fun parse(id: String): Pair<Int, Int>? {
        val p = id.split(":")
        return if (p.size == 2) (p[0].toIntOrNull() ?: return null) to (p[1].toIntOrNull() ?: return null) else null
    }

    private fun finish() { state = "idle"; current = null }

    fun play(ctx: Context, key: Long, text: String) {
        init(ctx)
        if (current == key && state == "paused") { speakFrom(index); return }
        stop()
        parts = sentences(clean(text))
        if (parts.isEmpty()) return
        index = 0
        current = key
        state = "speaking"
        if (ready) speakFrom(0) else waiting = { speakFrom(0) }
    }

    private fun speakFrom(i: Int) {
        val t = tts ?: return
        session++
        val urdu = parts.joinToString(" ").count { it in '؀'..'ۿ' } > parts.sumOf { it.length } / 5
        val r = t.setLanguage(if (urdu) Locale("ur", "PK") else Locale.UK)
        note = if (urdu && (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED))
            "Urdu voice not installed: Settings > Text-to-speech > Google > install Urdu" else ""
        for (j in i until parts.size) {
            t.speak(parts[j], if (j == i) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, null, "$session:$j")
        }
        state = "speaking"
    }

    fun pause() {
        if (state != "speaking") return
        state = "paused"
        session++                      // the stop below must not end the reading
        tts?.stop()
    }

    fun stop() {
        session++
        tts?.stop()
        finish()
    }

    /** Markdown answer -> text for speaking. */
    fun clean(text: String): String {
        var t = text
        t = t.replace(Regex("```.*?```", RegexOption.DOT_MATCHES_ALL), " (code skipped) ")
        t = t.replace(Regex("`([^`]*)`"), "$1")
        t = t.replace(Regex("\\[([^\\]]+)]\\([^)]*\\)"), "$1")
        t = t.replace(Regex("https?://\\S+"), " link ")
        t = t.replace(Regex("(?m)^\\s*\\|?\\s*:?-{3,}.*$"), " ")
        t = t.replace(Regex("(?m)^\\s*\\|(.*)\\|\\s*$")) { m -> m.groupValues[1].split("|").map { it.trim() }.filter { it.isNotEmpty() }.joinToString(", ") }
        t = t.replace("|", ", ")
        t = t.replace(Regex("(?m)^\\s{0,3}#{1,6}\\s*"), "")
        t = t.replace(Regex("(?m)^\\s*[-*•]\\s+"), "")
        t = t.replace(Regex("[*_~>#]"), "")
        t = t.replace(Regex("[\\x{1F300}-\\x{1FAFF}\\x{2600}-\\x{27BF}]"), " ")
        return t.trim()
    }

    private fun sentences(t: String): List<String> =
        t.split(Regex("(?<=[.!?؟۔])\\s+|\\n+")).map { it.trim() }.filter { it.length > 1 }
            .flatMap { s -> if (s.length <= 3500) listOf(s) else s.chunked(3500) }
}
