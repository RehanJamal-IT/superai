package com.rehan.superai

import android.content.Context
import com.google.android.gms.auth.api.identity.AuthorizationRequest
import com.google.android.gms.auth.api.identity.AuthorizationResult
import com.google.android.gms.auth.api.identity.Identity
import com.google.android.gms.common.api.Scope
import kotlinx.coroutines.suspendCancellableCoroutine
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import kotlin.coroutines.resume

/**
 * Backup of SuperAI data (chats, memory, forex progress, settings) to YOUR Google Drive,
 * in a visible folder "SuperAI Backup" -> file "superai_backup.json".
 * Permission used: drive.file = SuperAI can only see the files it created itself, nothing else in your Drive.
 */
object Drive {
    private const val FOLDER = "SuperAI Backup"
    private const val FILE = "superai_backup.json"
    private val SCOPES = listOf(Scope("https://www.googleapis.com/auth/drive.file"), Scope("email"))

    fun request(): AuthorizationRequest = AuthorizationRequest.builder().setRequestedScopes(SCOPES).build()

    /** Token without showing any screen (works after the first approval). Null if the user must approve again. */
    suspend fun silentToken(ctx: Context): String? = suspendCancellableCoroutine { cont ->
        Identity.getAuthorizationClient(ctx).authorize(request())
            .addOnSuccessListener { r: AuthorizationResult -> cont.resume(if (r.hasResolution()) null else r.accessToken) }
            .addOnFailureListener { cont.resume(null) }
    }

    // ------------------------------------------------------------- REST helpers
    private fun call(method: String, url: String, token: String, body: String? = null,
                     contentType: String = "application/json; charset=UTF-8"): String {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 20000
        c.readTimeout = 60000
        c.setRequestProperty("Authorization", "Bearer $token")
        if (method == "PATCH") {                       // HttpURLConnection has no PATCH -> Google's override header
            c.requestMethod = "POST"
            c.setRequestProperty("X-HTTP-Method-Override", "PATCH")
        } else c.requestMethod = method
        if (body != null) {
            c.doOutput = true
            c.setRequestProperty("Content-Type", contentType)
            c.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        }
        try {
            val code = c.responseCode
            val text = (if (code in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) throw RuntimeException("Google Drive error $code: ${text.take(200)}")
            return text
        } finally {
            c.disconnect()
        }
    }

    fun email(token: String): String = try {
        JSONObject(call("GET", "https://www.googleapis.com/oauth2/v3/userinfo", token)).optString("email")
    } catch (_: Exception) { "" }

    private fun find(token: String, q: String): String? {
        val url = "https://www.googleapis.com/drive/v3/files?spaces=drive&fields=files(id,name,modifiedTime)&q=" +
            URLEncoder.encode(q, "UTF-8")
        val files = JSONObject(call("GET", url, token)).getJSONArray("files")
        return if (files.length() > 0) files.getJSONObject(0).getString("id") else null
    }

    private fun folderId(token: String, create: Boolean): String? {
        val q = "name='$FOLDER' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        find(token, q)?.let { return it }
        if (!create) return null
        val meta = JSONObject().put("name", FOLDER).put("mimeType", "application/vnd.google-apps.folder")
        return JSONObject(call("POST", "https://www.googleapis.com/drive/v3/files?fields=id", token, meta.toString())).getString("id")
    }

    /** Upload (create or replace) the backup file. */
    fun upload(token: String, json: String) = uploadNamed(token, FILE, json)

    /** Create or replace any JSON file in "SuperAI Backup" (e.g. the phone's action queue for the laptop). */
    fun uploadNamed(token: String, name: String, json: String) {
        val FILE = name
        val folder = folderId(token, true)!!
        val existing = find(token, "name='$FILE' and '$folder' in parents and trashed=false")
        if (existing != null) {
            call("PATCH", "https://www.googleapis.com/upload/drive/v3/files/$existing?uploadType=media", token, json,
                "application/json")
        } else {
            val b = "superai_boundary_7x"
            val meta = JSONObject().put("name", FILE).put("parents", org.json.JSONArray().put(folder)).put("mimeType", "application/json")
            val body = "--$b\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n$meta\r\n" +
                "--$b\r\nContent-Type: application/json\r\n\r\n$json\r\n--$b--"
            call("POST", "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id", token, body,
                "multipart/related; boundary=$b")
        }
    }

    /** Any file in "SuperAI Backup" by name (e.g. the laptop's superai_laptop_view.json), or null. */
    fun downloadNamed(token: String, name: String): String? {
        val folder = folderId(token, false) ?: return null
        val id = find(token, "name='$name' and '$folder' in parents and trashed=false") ?: return null
        return call("GET", "https://www.googleapis.com/drive/v3/files/$id?alt=media", token)
    }

    /** Download the backup file, or null if there is none yet. */
    fun download(token: String): String? {
        val folder = folderId(token, false) ?: return null
        val id = find(token, "name='$FILE' and '$folder' in parents and trashed=false") ?: return null
        return call("GET", "https://www.googleapis.com/drive/v3/files/$id?alt=media", token)
    }
}
