package com.metac.ithelp

import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.net.Uri
import androidx.core.content.FileProvider
import androidx.exifinterface.media.ExifInterface
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** The problem types. `key` must match SuperAI's helpdesk categories (so the ticket gets the right category). */
data class Kind(val icon: String, val label: String, val key: String, val hint: String)

val KINDS = listOf(
    Kind("💻", "Computer / Laptop", "Hardware", "What happens? e.g. 'laptop does not start', 'blue screen', 'very slow', 'screen broken'"),
    Kind("🔑", "Password / Login", "Password / Account", "Which system? e.g. 'Windows locked', 'Microsoft 365 password expired', 'MFA new phone'. NEVER write your password."),
    Kind("📧", "Email / Outlook", "Email / Outlook", "e.g. 'Outlook not opening', 'cannot send emails', 'mailbox full', 'shared mailbox missing'"),
    Kind("🌐", "Internet / Wi-Fi", "Network / Internet", "Where? All people or only you? Cable or Wi-Fi? e.g. 'no internet on 5th floor'"),
    Kind("🖨", "Printer / Scanner", "Printer / Scanner", "Which printer / where? What does the printer screen say?"),
    Kind("📦", "Software / App", "Software / Install", "Which program? e.g. 'AutoCAD crash', 'need Adobe installed', 'Primavera error'"),
    Kind("📁", "Shared folder / Access", "Access / Permissions", "Which folder or system do you need, and why?"),
    Kind("👥", "Teams / Office 365", "Microsoft 365 / Teams", "e.g. 'Teams no sound', 'OneDrive not syncing', 'Excel not activated'"),
    Kind("🔒", "VPN / Remote", "VPN / Remote", "e.g. 'FortiClient not connecting from home / site'"),
    Kind("📱", "Phone / Mobile", "Phone / Mobile", "e.g. 'company email on new phone', 'IP phone not working'"),
    Kind("⚠️", "Suspicious email / Virus", "Security", "What happened? Did you click a link or open a file? Don't delete the email."),
    Kind("➕", "Other / New user", "Other", "Tell us what you need"),
)

data class Urgency(val label: String, val value: String, val explain: String)

val URGENCIES = listOf(
    Urgency("Low", "Low", "when possible"),
    Urgency("Normal", "Normal", "I can still work"),
    Urgency("High", "High", "I can't work"),
    Urgency("Critical", "Critical", "many people / whole office stopped"),
)

data class Profile(val name: String = "", val dept: String = "", val phone: String = "", val location: String = "",
                   val email: String = "", val device: String = "") {
    val emailOk get() = Regex("^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$").matches(email.trim())
    val phoneOk get() = phone.filter { it.isDigit() }.length in 7..15
    val ok get() = name.isNotBlank() && dept.isNotBlank() && emailOk && phoneOk
}

data class Sent(val time: Long, val title: String, val kind: String, val urgency: String, val photos: Int,
                val ticket: String = "")

/** Saved on the phone only (private app storage). */
class Store(ctx: Context) {
    private val p = ctx.getSharedPreferences("ithelp", Context.MODE_PRIVATE)

    var profile: Profile
        get() = Profile(p.getString("name", "")!!, p.getString("dept", "")!!, p.getString("phone", "")!!,
            p.getString("loc", "")!!, p.getString("email", "")!!, p.getString("device", "")!!)
        set(v) = p.edit().putString("name", v.name.trim()).putString("dept", v.dept.trim())
            .putString("phone", v.phone.trim()).putString("loc", v.location.trim()).putString("email", v.email.trim())
            .putString("device", v.device.trim()).apply()

    var useGps: Boolean
        get() = p.getBoolean("gps", true)
        set(v) = p.edit().putBoolean("gps", v).apply()

    fun history(): List<Sent> = try {
        val a = JSONArray(p.getString("sent", "[]"))
        (0 until a.length()).map { a.getJSONObject(it) }.map {
            Sent(it.getLong("t"), it.optString("ti"), it.optString("k"), it.optString("u"), it.optInt("p"),
                it.optString("n"))
        }
    } catch (_: Exception) { emptyList() }

    fun saveHistory(list: List<Sent>) {
        val a = JSONArray()
        list.take(100).forEach {
            a.put(JSONObject().put("t", it.time).put("ti", it.title).put("k", it.kind).put("u", it.urgency)
                .put("p", it.photos).put("n", it.ticket))
        }
        p.edit().putString("sent", a.toString()).apply()
    }
}

object Photos {
    private fun dir(ctx: Context) = File(ctx.cacheDir, "photos").apply { mkdirs() }

    /** An empty file for the camera to write into. */
    fun newCameraFile(ctx: Context): Pair<File, Uri> {
        val f = File(dir(ctx), "camera_${System.currentTimeMillis()}.jpg")
        return f to FileProvider.getUriForFile(ctx, ctx.packageName + ".files", f)
    }

    /** Makes a small JPEG copy (max 1600 px, right way up) so the e-mail is not too big. Returns its share uri. */
    fun prepare(ctx: Context, src: Uri, n: Int): Uri? = try {
        val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        ctx.contentResolver.openInputStream(src)?.use { BitmapFactory.decodeStream(it, null, opts) }
        var sample = 1
        while (maxOf(opts.outWidth, opts.outHeight) / sample > 2400) sample *= 2
        val bmp0 = ctx.contentResolver.openInputStream(src)?.use {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
        } ?: throw IllegalStateException("cannot read picture")
        val rot = try {
            ctx.contentResolver.openInputStream(src)?.use {
                when (ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1)) {
                    ExifInterface.ORIENTATION_ROTATE_90 -> 90f
                    ExifInterface.ORIENTATION_ROTATE_180 -> 180f
                    ExifInterface.ORIENTATION_ROTATE_270 -> 270f
                    else -> 0f
                }
            } ?: 0f
        } catch (_: Exception) { 0f }
        val scale = minOf(1f, 1600f / maxOf(bmp0.width, bmp0.height))
        val m = Matrix().apply { postScale(scale, scale); postRotate(rot) }
        val bmp = Bitmap.createBitmap(bmp0, 0, 0, bmp0.width, bmp0.height, m, true)
        val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(Date())
        val out = File(dir(ctx), "photo_${n}_$stamp.jpg")
        out.outputStream().use { bmp.compress(Bitmap.CompressFormat.JPEG, 82, it) }
        FileProvider.getUriForFile(ctx, ctx.packageName + ".files", out)
    } catch (_: Exception) { null }

    /** Old photo copies are deleted after a day. */
    fun cleanup(ctx: Context) {
        dir(ctx).listFiles()?.forEach { if (System.currentTimeMillis() - it.lastModified() > 86_400_000L) it.delete() }
    }
}

/** Who gets the ticket. First one = default. From ithelp.properties: recipients=Name|Role|email;Name|Role|email */
data class Recipient(val name: String, val role: String, val email: String)

val RECIPIENTS: List<Recipient> = BuildConfig.RECIPIENTS.split(";").mapNotNull { r ->
    val p = r.split("|").map { it.trim() }
    if (p.size >= 3 && p[2].contains("@")) Recipient(p[0], p[1], p[2]) else null
}.ifEmpty { listOf(Recipient("IT", BuildConfig.TEAM, BuildConfig.IT_EMAIL)) }

object Mail {
    const val TAG = "[IT-TICKET]"

    fun body(p: Profile, kind: Kind, urgency: Urgency, problem: String, photos: Int, gps: Gps? = null,
             to: Recipient? = null): String = buildString {
        append("--- ${BuildConfig.COMPANY} IT HELP ---\n")
        if (to != null) append("Sent to: ${to.name} - ${to.role}\n")
        append("Name: ${p.name}\n")
        append("Department: ${p.dept}\n")
        append("Phone: ${p.phone}\n")
        if (p.location.isNotBlank()) append("Location: ${p.location}\n")
        if (p.email.isNotBlank()) append("Email: ${p.email}\n")
        append("Category: ${kind.key}\n")
        append("Urgency: ${urgency.value} - ${urgency.explain}\n")
        if (p.device.isNotBlank()) append("Device: ${p.device}\n")
        if (gps != null) {
            append("GPS: ${gps.text()}\n")
            append("Map: https://maps.google.com/?q=${"%.5f".format(Locale.ROOT, gps.lat)},${"%.5f".format(Locale.ROOT, gps.lon)}\n")
        }
        append("Problem:\n${problem.trim()}\n")
        if (photos > 0) append("\n($photos photo(s) attached)\n")
        append("--- sent from ${BuildConfig.COMPANY} IT Help app v${BuildConfig.VERSION_NAME} ---\n")
    }

    /** Opens the phone's mail app (only mail apps) with everything filled in - the user presses Send there. */
    fun intent(to: String, subject: String, text: String, photos: List<Uri>): Intent {
        val i = if (photos.size > 1) Intent(Intent.ACTION_SEND_MULTIPLE) else Intent(Intent.ACTION_SEND)
        i.type = if (photos.isEmpty()) "message/rfc822" else "image/jpeg"
        i.putExtra(Intent.EXTRA_EMAIL, arrayOf(to))
        // copy to the IT manager's ticket system (SuperAI) when the ticket goes to someone else
        val cc = BuildConfig.CC_EMAIL
        if (cc.contains("@") && !cc.equals(to, true)) i.putExtra(Intent.EXTRA_CC, arrayOf(cc))
        i.putExtra(Intent.EXTRA_SUBJECT, subject)
        i.putExtra(Intent.EXTRA_TEXT, text)
        if (photos.size > 1) i.putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(photos))
        else if (photos.size == 1) i.putExtra(Intent.EXTRA_STREAM, photos[0])
        if (photos.isNotEmpty()) {
            val clip = ClipData.newRawUri("photo", photos[0])
            photos.drop(1).forEach { clip.addItem(ClipData.Item(it)) }
            i.clipData = clip
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        i.selector = Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:"))     // show only e-mail apps
        return i
    }

    const val OUTLOOK = "com.microsoft.office.outlook"
    const val GMAIL = "com.google.android.gm"

    /** Same e-mail, but opened directly in one app (Outlook or Gmail) - the user only presses Send. */
    fun intentFor(app: String, to: String, subject: String, text: String, photos: List<Uri>): Intent {
        val i = intent(to, subject, text, photos)
        i.selector = null                    // go straight to the chosen app
        i.setPackage(app)
        if (photos.isEmpty()) i.type = "text/plain"
        return i
    }
}


/** Phone location (only when the employee allows it - shown on screen before sending). */
data class Gps(val lat: Double, val lon: Double, val accuracy: Float, val time: Long) {
    fun text(): String {
        val ageMin = ((System.currentTimeMillis() - time) / 60000).coerceAtLeast(0)
        return "%.5f,%.5f (±%d m, %d min ago)".format(Locale.ROOT, lat, lon, accuracy.toInt(), ageMin)
    }
}

object Where {
    fun allowed(ctx: Context) =
        androidx.core.content.ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.ACCESS_FINE_LOCATION) ==
            android.content.pm.PackageManager.PERMISSION_GRANTED ||
            androidx.core.content.ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.ACCESS_COARSE_LOCATION) ==
            android.content.pm.PackageManager.PERMISSION_GRANTED

    /** Fresh location (GPS or network), falls back to the last known one. Calls back on the main thread. */
    @android.annotation.SuppressLint("MissingPermission")
    fun get(ctx: Context, done: (Gps?) -> Unit) {
        if (!allowed(ctx)) { done(null); return }
        val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as android.location.LocationManager
        val providers = lm.getProviders(true)
        val last = providers.mapNotNull { try { lm.getLastKnownLocation(it) } catch (_: Exception) { null } }
            .maxByOrNull { it.time }
        val provider = when {
            android.location.LocationManager.GPS_PROVIDER in providers -> android.location.LocationManager.GPS_PROVIDER
            android.location.LocationManager.NETWORK_PROVIDER in providers -> android.location.LocationManager.NETWORK_PROVIDER
            else -> null
        }
        fun of(l: android.location.Location?) = l?.let { Gps(it.latitude, it.longitude, it.accuracy, it.time) }
        if (provider == null) { done(of(last)); return }
        val main = android.os.Handler(android.os.Looper.getMainLooper())
        var answered = false
        val cancel = android.os.CancellationSignal()
        main.postDelayed({ if (!answered) { answered = true; cancel.cancel(); done(of(last)) } }, 20_000)
        try {
            androidx.core.location.LocationManagerCompat.getCurrentLocation(lm, provider, cancel,
                androidx.core.content.ContextCompat.getMainExecutor(ctx)) { loc ->
                if (!answered) { answered = true; done(of(loc) ?: of(last)) }
            }
        } catch (_: Exception) {
            if (!answered) { answered = true; done(of(last)) }
        }
    }
}
