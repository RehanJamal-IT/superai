package com.rehan.superai

import android.content.Context
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Content
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.Conversation
import com.google.ai.edge.litertlm.ConversationConfig
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.Message
import com.google.ai.edge.litertlm.SamplerConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.withContext
import java.io.File

/**
 * The on-device brain. Runs a .litertlm model (e.g. Gemma 4 E4B / E2B) with Google's LiteRT-LM,
 * on the phone's GPU (falls back to CPU). No internet is used.
 */
object AiEngine {
    private var engine: Engine? = null
    private var conversation: Conversation? = null
    var backendName = ""
        private set
    /** true when the model can look at pictures (Gemma 4 can). */
    var canSee = false
        private set

    /** How many tokens one conversation may hold (prompt + history + answer). Gemma 4 can do much more than the
     *  default 4096; 8192 keeps memory use OK on the phone. */
    const val MAX_TOKENS = 8192
    /** The REAL limit of the loaded model file. Some .litertlm files are built with a fixed 4096 window and ignore
     *  MAX_TOKENS - when the model says "... 4300 >= 4096" we learn 4096, remember it for this model file and
     *  retry automatically, so the error never reaches the chat again. */
    var limit = MAX_TOKENS
        private set
    private var prefs: android.content.SharedPreferences? = null
    private var modelKey = ""
    private val room get() = (limit * 0.88).toInt()          // safety margin: the estimate is never exact
    private val ANSWER_ROOM get() = if (limit >= 8000) 1400 else 900   // keep space for the answer
    private var used = 0                          // tokens already inside the current conversation (estimate)

    /** Read the real limit from an error like "Exceeding the maximum number of tokens allowed: 4300 >= 4096".
     *  Returns true when it was a "too long" error (then the caller retries). */
    fun learnLimit(msg: String?): Boolean {
        val m = msg ?: return false
        if (!(m.contains("too long", true) || m.contains("maximum number of tokens", true))) return false
        val n = Regex(""">=\s*(\d{3,6})""").find(m)?.groupValues?.get(1)?.toIntOrNull()
        if (n != null && n in 512 until limit) {
            limit = n                                      // the model's real window, remembered for next time
            prefs?.edit()?.putInt(modelKey, n)?.apply()
        } else if (limit > 1500) {
            limit = limit * 85 / 100                       // already known / no number: be more careful this time
        }
        return true
    }

    /** Rough token count (Urdu / Arabic script needs more tokens per letter than English). */
    fun est(s: String): Int {
        val nonLatin = s.count { it.code > 0x024F }
        return (s.length - nonLatin) / 3 + nonLatin + 8
    }

    fun modelFile(ctx: Context) = File(File(ctx.filesDir, "models").apply { mkdirs() }, "model.litertlm")
    fun hasModel(ctx: Context) = modelFile(ctx).let { it.exists() && it.length() > 10_000_000 }
    val isLoaded get() = engine != null

    /** Load the model. Tries GPU first (fast), then CPU. Takes 5-20 seconds. */
    suspend fun load(ctx: Context, preferGpu: Boolean): String = withContext(Dispatchers.IO) {
        close()
        val path = modelFile(ctx).absolutePath
        prefs = ctx.getSharedPreferences("ai_engine", Context.MODE_PRIVATE)
        modelKey = "limit_" + modelFile(ctx).length() + "_" + modelFile(ctx).lastModified()
        limit = prefs?.getInt(modelKey, MAX_TOKENS) ?: MAX_TOKENS
        val cache = File(ctx.cacheDir, "llm").apply { mkdirs() }.absolutePath
        val order = if (preferGpu) listOf("GPU", "CPU") else listOf("CPU")
        var lastError: Throwable? = null
        fun mk(b: String) = if (b == "GPU") Backend.GPU() else Backend.CPU()
        for (b in order) {
            // first with "eyes" (picture understanding), then text-only if this model/phone can't do pictures
            for (vision in listOf(true, false)) {
                try {
                    val cfg = if (vision) EngineConfig(modelPath = path, backend = mk(b), visionBackend = mk(b),
                                                         maxNumTokens = MAX_TOKENS, cacheDir = cache)
                              else EngineConfig(modelPath = path, backend = mk(b), maxNumTokens = MAX_TOKENS, cacheDir = cache)
                    val e = Engine(cfg)
                    e.initialize()
                    engine = e
                    backendName = b
                    canSee = vision
                    return@withContext "Brain ready ($b${if (vision) ", can see pictures" else ""})"
                } catch (t: Throwable) {
                    lastError = t
                }
            }
        }
        throw RuntimeException("Could not load the model: ${lastError?.message}", lastError)
    }

    /** Start a fresh conversation with the system prompt and recent history (so it remembers the chat). */
    fun newConversation(system: String, history: List<ChatMsg>) {
        val e = engine ?: throw IllegalStateException("Model not loaded")
        try { conversation?.close() } catch (_: Throwable) {}
        // newest messages first until the budget is full (long answers are shortened) -> never "too long"
        // a very long system prompt (memory notes, data) is cut so question + answer always fit
        val sys = if (est(system) > room * 2 / 5) system.take((system.length * (room * 2 / 5).toDouble() / est(system)).toInt()) + "\n…" else system
        val budget = room / 2 - est(sys)
        val picked = ArrayList<ChatMsg>()
        var total = 0
        for (m in history.filter { it.text.isNotBlank() }.takeLast(12).reversed()) {
            val text = if (m.text.length > 1500) m.text.take(1500) + " …" else m.text
            val t = est(text)
            if (total + t > budget) break
            picked.add(0, m.copy(text = text))
            total += t
        }
        // the model expects the turns to start with the user
        while (picked.isNotEmpty() && !picked.first().fromUser) picked.removeAt(0)
        val initial = picked.map { if (it.fromUser) Message.user(it.text) else Message.model(it.text) }
        used = est(sys) + total
        conversation = e.createConversation(
            ConversationConfig(
                systemInstruction = Contents.of(sys),
                initialMessages = initial,
                samplerConfig = SamplerConfig(topK = 40, topP = 0.95, temperature = 0.7),
            )
        )
    }

    /** Before a question: if the conversation would get too long, start it again with less history. */
    fun ensureRoom(system: String, history: List<ChatMsg>, prompt: String) {
        if (engine == null) return
        if (conversation == null || used + est(prompt) + ANSWER_ROOM > room) newConversation(system, history)
        if (used + est(prompt) + ANSWER_ROOM > room) newConversation(system, emptyList())
    }

    /** Count the answer into the conversation size. */
    fun noteAnswer(answer: String) { used += est(answer) }

    /** Very long question (big file / data): keep the start and the end so it fits. */
    fun fit(prompt: String): String {
        val free = (room - used - ANSWER_ROOM).coerceAtLeast(300)
        if (est(prompt) <= free) return prompt
        val keepChars = (prompt.length * free.toDouble() / est(prompt) * 0.9).toInt().coerceAtLeast(500)
        val head = prompt.take(keepChars * 2 / 3)
        val tail = prompt.takeLast(keepChars / 3)
        return "$head\n…(shortened to fit)…\n$tail"
    }

    /** Streams the answer as text pieces. */
    fun ask(text: String): Flow<String> {
        val c = conversation ?: throw IllegalStateException("No conversation")
        used += est(text)
        return c.sendMessageAsync(text).map { textOf(it) }.flowOn(Dispatchers.IO)
    }

    /** Question together with pictures (photos, screenshots, scanned pages). */
    fun askWithImages(text: String, images: List<String>): Flow<String> {
        val c = conversation ?: throw IllegalStateException("No conversation")
        if (images.isEmpty() || !canSee) return ask(text)
        used += est(text) + 260 * images.size
        val parts = images.map { Content.ImageFile(it) } + Content.Text(text)
        return c.sendMessageAsync(Contents.of(*parts.toTypedArray())).map { textOf(it) }.flowOn(Dispatchers.IO)
    }

    fun close() {
        try { conversation?.close() } catch (_: Throwable) {}
        try { engine?.close() } catch (_: Throwable) {}
        conversation = null
        engine = null
    }

    /** Plain text from a Message (works across library versions). */
    private fun textOf(m: Message): String {
        try {
            val v = m.javaClass.getMethod("getText").invoke(m)
            if (v is String) return v
        } catch (_: Throwable) {}
        return m.toString()
    }
}
