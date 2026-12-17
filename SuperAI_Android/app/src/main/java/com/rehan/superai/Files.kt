package com.rehan.superai

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.text.PDFTextStripper
import java.io.File
import java.io.OutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

/** A file the user added to the chat (picture, PDF, Word, Excel, PowerPoint, text/CSV/code). */
data class Attachment(
    val name: String,
    val kind: String,              // "Picture", "PDF", "Word", "Excel", "PowerPoint", "Text"
    val text: String,              // everything readable from the file (tables as  a | b | c  rows)
    val images: List<String>,      // picture files (jpg) the AI can look at
    val note: String = "",         // e.g. "first 30 pages only"
)

/**
 * Reads files fully ON THE PHONE (nothing is uploaded), and writes the AI's answers back out as
 * Word (.docx), Excel (.xlsx), CSV or text files.
 */
object Files {
    private const val MAX_TEXT = 400_000          // characters kept from one file
    private const val MAX_ROWS = 3000              // Excel rows per sheet

    // ================================================================== READ
    fun read(ctx: Context, uri: Uri): Attachment {
        val name = displayName(ctx, uri)
        val ext = name.substringAfterLast('.', "").lowercase()
        val mime = ctx.contentResolver.getType(uri) ?: ""
        val bytes = ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes() }
        return when {
            ext in setOf("jpg", "jpeg", "png", "webp", "bmp", "gif", "heic", "heif") || mime.startsWith("image/") ->
                picture(ctx, name, bytes)
            ext == "pdf" || mime == "application/pdf" -> pdf(ctx, name, bytes)
            ext in setOf("docx", "docm", "dotx") -> Attachment(name, "Word", cap(docx(bytes)), emptyList())
            ext in setOf("xlsx", "xlsm", "xltx") -> Attachment(name, "Excel", cap(xlsx(bytes)), emptyList())
            ext in setOf("pptx", "ppsx") -> Attachment(name, "PowerPoint", cap(pptx(bytes)), emptyList())
            ext in setOf("doc", "xls", "ppt") -> throw IllegalArgumentException(
                "Old Office format (.$ext). Open it in Word/Excel and \"Save as\" .docx / .xlsx / .pptx, then add it again.")
            else -> {
                val t = String(bytes, Charsets.UTF_8)
                val printable = t.take(4000).count { it == '\n' || it == '\t' || it == '\r' || !it.isISOControl() }
                if (t.isNotEmpty() && printable < t.take(4000).length * 0.95)
                    throw IllegalArgumentException("I can't read this type of file (.$ext).")
                Attachment(name, "Text", cap(t.removePrefix("﻿")), emptyList())
            }
        }
    }

    private fun cap(t: String) = if (t.length > MAX_TEXT) t.take(MAX_TEXT) + "\n…(file cut here, too long)" else t

    fun displayName(ctx: Context, uri: Uri): String =
        ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        } ?: uri.lastPathSegment?.substringAfterLast('/') ?: "file"

    // ---------------------------------------------------------------- pictures (AI looks at it + reads its text)
    private fun picture(ctx: Context, name: String, bytes: ByteArray): Attachment {
        val bmp = decodeScaled(bytes, 1280) ?: throw IllegalArgumentException("Could not open this picture.")
        val path = saveJpg(ctx, bmp)
        val ocr = ocr(bmp)
        return Attachment(name, "Picture", if (ocr.isBlank()) "" else "TEXT FOUND IN THE PICTURE:\n$ocr", listOf(path))
    }

    private fun decodeScaled(bytes: ByteArray, maxSide: Int): Bitmap? {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, o)
        var sample = 1
        while (o.outWidth / (sample * 2) >= maxSide || o.outHeight / (sample * 2) >= maxSide) sample *= 2
        val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample })
            ?: return null
        val scale = maxSide.toFloat() / maxOf(bmp.width, bmp.height)
        return if (scale < 1f) Bitmap.createScaledBitmap(bmp, (bmp.width * scale).toInt(), (bmp.height * scale).toInt(), true) else bmp
    }

    private fun saveJpg(ctx: Context, bmp: Bitmap): String {
        val dir = File(ctx.cacheDir, "attach").apply { mkdirs() }
        // keep the folder small: delete pictures older than 1 day
        dir.listFiles()?.filter { System.currentTimeMillis() - it.lastModified() > 86_400_000 }?.forEach { it.delete() }
        val f = File(dir, "img_${System.nanoTime()}.jpg")
        f.outputStream().use { bmp.compress(Bitmap.CompressFormat.JPEG, 90, it) }
        return f.absolutePath
    }

    /** Offline text recognition (Google ML Kit, runs on the phone). */
    private fun ocr(bmp: Bitmap): String = try {
        val client = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        val r = Tasks.await(client.process(InputImage.fromBitmap(bmp, 0)))
        client.close()
        r.text.trim()
    } catch (_: Throwable) { "" }

    // ---------------------------------------------------------------- PDF
    private fun pdf(ctx: Context, name: String, bytes: ByteArray): Attachment {
        var text = ""
        var pages = 0
        try {
            PDFBoxResourceLoader.init(ctx)
            PDDocument.load(bytes).use { doc ->
                pages = doc.numberOfPages
                val s = PDFTextStripper().apply { sortByPosition = true; startPage = 1; endPage = minOf(pages, 300) }
                text = s.getText(doc)
            }
        } catch (_: Throwable) { }
        if (text.trim().length > 40) {
            return Attachment(name, "PDF", cap(text.replace(Regex("\n{3,}"), "\n\n")), emptyList(),
                if (pages > 300) "first 300 of $pages pages" else "$pages pages")
        }
        // scanned PDF (only pictures): render the first pages, read them with OCR and let the AI look at them
        val tmp = File(ctx.cacheDir, "tmp.pdf").apply { writeBytes(bytes) }
        val imgs = ArrayList<String>()
        val sb = StringBuilder()
        ParcelFileDescriptor.open(tmp, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
            PdfRenderer(fd).use { r ->
                pages = r.pageCount
                for (i in 0 until minOf(r.pageCount, 10)) {
                    r.openPage(i).use { p ->
                        val scale = 1600f / maxOf(p.width, p.height)
                        val bmp = Bitmap.createBitmap((p.width * scale).toInt(), (p.height * scale).toInt(), Bitmap.Config.ARGB_8888)
                        bmp.eraseColor(Color.WHITE)
                        p.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                        sb.append("--- page ${i + 1} ---\n").append(ocr(bmp)).append("\n")
                        if (imgs.size < 3) imgs += saveJpg(ctx, bmp)
                    }
                }
            }
        }
        tmp.delete()
        return Attachment(name, "PDF (scanned)", cap(sb.toString()), imgs,
            if (pages > 10) "scanned PDF - first 10 of $pages pages read" else "scanned PDF, $pages pages")
    }

    // ---------------------------------------------------------------- Office files (they are zip files with XML inside)
    private fun unzip(bytes: ByteArray, want: (String) -> Boolean): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        ZipInputStream(bytes.inputStream()).use { z ->
            while (true) {
                val e = z.nextEntry ?: break
                if (!e.isDirectory && want(e.name)) out[e.name] = String(z.readBytes(), Charsets.UTF_8)
            }
        }
        return out
    }

    private fun xmlText(s: String) = s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"")
        .replace("&apos;", "'").replace(Regex("&#(\\d+);")) { it.groupValues[1].toInt().toChar().toString() }
        .replace("&amp;", "&")

    private fun docx(bytes: ByteArray): String {
        val xml = unzip(bytes) { it == "word/document.xml" }["word/document.xml"]
            ?: throw IllegalArgumentException("This Word file looks damaged.")
        val body = xml.replace(Regex("<w:tab/>"), "\t").replace(Regex("<w:br[^>]*/>"), "\n")
            .replace("</w:tc>", " | ").replace("</w:tr>", "\n").replace("</w:p>", "\n")
        val t = Regex("<w:t(?:\\s[^>]*)?>([^<]*)</w:t>|(\n|\t| \\| )").findAll(body).joinToString("") {
            it.groupValues[1].ifEmpty { it.groupValues[2] }
        }
        return xmlText(t).replace(Regex("\n{3,}"), "\n\n").trim()
    }

    private fun pptx(bytes: ByteArray): String {
        val slides = unzip(bytes) { it.matches(Regex("ppt/slides/slide\\d+\\.xml")) }
            .toSortedMap(compareBy { it.filter(Char::isDigit).toIntOrNull() ?: 0 })
        return slides.entries.mapIndexed { i, (_, xml) ->
            val paras = xml.split("</a:p>").map { p ->
                Regex("<a:t>([^<]*)</a:t>").findAll(p).joinToString("") { it.groupValues[1] }
            }.filter { it.isNotBlank() }
            "--- Slide ${i + 1} ---\n" + xmlText(paras.joinToString("\n"))
        }.joinToString("\n\n")
    }

    private fun xlsx(bytes: ByteArray): String {
        val files = unzip(bytes) {
            it == "xl/sharedStrings.xml" || it == "xl/workbook.xml" || it == "xl/_rels/workbook.xml.rels" ||
                it.matches(Regex("xl/worksheets/sheet\\d+\\.xml"))
        }
        val shared = files["xl/sharedStrings.xml"]?.let { s ->
            Regex("<si>(.*?)</si>", RegexOption.DOT_MATCHES_ALL).findAll(s).map { si ->
                xmlText(Regex("<t(?:\\s[^>]*)?>([^<]*)</t>").findAll(si.groupValues[1]).joinToString("") { it.groupValues[1] })
            }.toList()
        } ?: emptyList()
        // sheet names in workbook order
        val rels = files["xl/_rels/workbook.xml.rels"]?.let { r ->
            Regex("<Relationship[^>]*>").findAll(r).associate { m ->
                val id = Regex("Id=\"([^\"]+)\"").find(m.value)?.groupValues?.get(1) ?: ""
                val target = Regex("Target=\"([^\"]+)\"").find(m.value)?.groupValues?.get(1) ?: ""
                id to "xl/" + target.removePrefix("/xl/").removePrefix("/")
            }
        } ?: emptyMap()
        val sheets = files["xl/workbook.xml"]?.let { w ->
            Regex("<sheet [^>]*>").findAll(w).map { m ->
                val nm = Regex("name=\"([^\"]+)\"").find(m.value)?.groupValues?.get(1) ?: "Sheet"
                val rid = Regex("r:id=\"([^\"]+)\"").find(m.value)?.groupValues?.get(1) ?: ""
                xmlText(nm) to (rels[rid] ?: "")
            }.toList()
        }?.filter { files.containsKey(it.second) }
            ?: files.keys.filter { it.startsWith("xl/worksheets/") }.map { it.substringAfterLast('/') to it }

        val sb = StringBuilder()
        for ((sheetName, path) in sheets) {
            val xml = files[path] ?: continue
            sb.append("=== Sheet: ").append(sheetName).append(" ===\n")
            var rows = 0
            for (row in Regex("<row(?:\\s[^>]*)?(?<!/)>(.*?)</row>", RegexOption.DOT_MATCHES_ALL).findAll(xml)) {
                if (++rows > MAX_ROWS) { sb.append("…(more rows not shown)\n"); break }
                val cells = sortedMapOf<Int, String>()
                for (c in Regex("<c ([^>]*?)(?:/>|>(.*?)</c>)", RegexOption.DOT_MATCHES_ALL).findAll(row.groupValues[1])) {
                    val attrs = c.groupValues[1]
                    val inner = c.groupValues[2]
                    val ref = Regex("r=\"([A-Z]+)\\d+\"").find(attrs)?.groupValues?.get(1) ?: continue
                    val type = Regex("t=\"([^\"]+)\"").find(attrs)?.groupValues?.get(1) ?: ""
                    val v = Regex("<v>([^<]*)</v>").find(inner)?.groupValues?.get(1)
                    val value = when (type) {
                        "s" -> v?.toIntOrNull()?.let { shared.getOrNull(it) } ?: ""
                        "inlineStr" -> xmlText(Regex("<t(?:\\s[^>]*)?>([^<]*)</t>").findAll(inner).joinToString("") { it.groupValues[1] })
                        "b" -> if (v == "1") "TRUE" else "FALSE"
                        else -> xmlText(v ?: "")
                    }
                    cells[colIndex(ref)] = value.replace("\n", " ")
                }
                if (cells.isEmpty() || cells.values.all { it.isBlank() }) continue
                val last = cells.lastKey()
                val rowNum = Regex("r=\"(\\d+)\"").find(row.value.substringBefore('>'))?.groupValues?.get(1) ?: rows.toString()
                sb.append(rowNum).append(": ").append((0..last).joinToString(" | ") { cells[it] ?: "" }).append('\n')
            }
            sb.append('\n')
        }
        return sb.toString().trim().ifEmpty { "(the workbook is empty)" }
    }

    private fun colIndex(letters: String) = letters.fold(0) { acc, ch -> acc * 26 + (ch - 'A' + 1) } - 1
    private fun colName(i: Int): String { var n = i + 1; var s = ""; while (n > 0) { val r = (n - 1) % 26; s = ('A' + r) + s; n = (n - 1) / 26 }; return s }

    /** Splits long text into parts for the AI (it reads big files part by part). */
    fun chunks(text: String, size: Int): List<String> {
        if (text.length <= size) return listOf(text)
        val out = ArrayList<String>()
        var i = 0
        while (i < text.length) {
            var end = minOf(text.length, i + size)
            if (end < text.length) {
                val nl = text.lastIndexOf('\n', end)
                if (nl > i + size / 2) end = nl
            }
            out += text.substring(i, end)
            i = end
        }
        return out
    }

    // ================================================================== WRITE (save an AI answer as a file)
    /** Markdown tables in the answer -> rows of cells. */
    fun tables(md: String): List<List<List<String>>> {
        val out = ArrayList<List<List<String>>>()
        var cur = ArrayList<List<String>>()
        for (line in md.lines()) {
            val l = line.trim()
            if (l.startsWith("|") && l.count { it == '|' } >= 2) {
                if (l.matches(Regex("^\\|?\\s*:?-{2,}.*"))) continue          // |---|---| separator
                cur.add(l.trim('|').split("|").map { it.trim().replace("**", "") })
            } else if (cur.isNotEmpty()) { out.add(cur); cur = ArrayList() }
        }
        if (cur.isNotEmpty()) out.add(cur)
        return out
    }

    fun write(out: OutputStream, fileName: String, text: String) {
        when (fileName.substringAfterLast('.', "").lowercase()) {
            "docx" -> writeDocx(out, text)
            "xlsx" -> writeXlsx(out, text)
            "csv" -> {
                val rows = tables(text).flatten().ifEmpty { text.lines().filter { it.isNotBlank() }.map { listOf(it) } }
                out.write(("﻿" + rows.joinToString("\r\n") { r -> r.joinToString(",") { csv(it) } }).toByteArray())
            }
            else -> out.write(text.toByteArray())
        }
    }

    private fun csv(s: String) = if (s.any { it == ',' || it == '"' || it == '\n' }) "\"" + s.replace("\"", "\"\"") + "\"" else s
    private fun esc(s: String) = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;")

    private fun zip(out: OutputStream, files: Map<String, String>) {
        ZipOutputStream(out).use { z ->
            files.forEach { (n, c) -> z.putNextEntry(ZipEntry(n)); z.write(c.toByteArray()); z.closeEntry() }
        }
    }

    private fun writeDocx(out: OutputStream, md: String) {
        val body = StringBuilder()
        val lines = md.lines()
        var i = 0
        fun run(t: String, bold: Boolean = false): String {
            // **bold** parts inside a line
            return t.split("**").mapIndexed { k, part ->
                if (part.isEmpty()) "" else
                    "<w:r>${if (bold || k % 2 == 1) "<w:rPr><w:b/></w:rPr>" else ""}<w:t xml:space=\"preserve\">${esc(part)}</w:t></w:r>"
            }.joinToString("")
        }
        while (i < lines.size) {
            val l = lines[i].trimEnd()
            val t = l.trim()
            when {
                t.startsWith("|") && t.count { it == '|' } >= 2 -> {           // table
                    val block = ArrayList<String>()
                    while (i < lines.size && lines[i].trim().startsWith("|")) { block.add(lines[i]); i++ }
                    val rows = tables(block.joinToString("\n")).firstOrNull() ?: emptyList()
                    body.append("<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/><w:tblW w:w=\"0\" w:type=\"auto\"/>")
                        .append("<w:tblBorders>")
                    listOf("top", "left", "bottom", "right", "insideH", "insideV").forEach {
                        body.append("<w:$it w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"999999\"/>")
                    }
                    body.append("</w:tblBorders></w:tblPr>")
                    rows.forEachIndexed { r, cells ->
                        body.append("<w:tr>")
                        cells.forEach { c -> body.append("<w:tc><w:p>").append(run(c, r == 0)).append("</w:p></w:tc>") }
                        body.append("</w:tr>")
                    }
                    body.append("</w:tbl><w:p/>")
                    continue
                }
                t.startsWith("#") -> {
                    val level = t.takeWhile { it == '#' }.length.coerceIn(1, 3)
                    body.append("<w:p><w:pPr><w:pStyle w:val=\"Heading$level\"/></w:pPr>")
                        .append(run(t.trimStart('#').trim())).append("</w:p>")
                }
                t.startsWith("- ") || t.startsWith("* ") || t.startsWith("• ") ->
                    body.append("<w:p><w:pPr><w:ind w:left=\"360\"/></w:pPr>").append(run("• " + t.substring(2))).append("</w:p>")
                else -> body.append("<w:p>").append(run(l)).append("</w:p>")
            }
            i++
        }
        val heading = { n: Int, sz: Int ->
            "<w:style w:type=\"paragraph\" w:styleId=\"Heading$n\"><w:name w:val=\"heading $n\"/><w:basedOn w:val=\"Normal\"/>" +
                "<w:pPr><w:spacing w:before=\"240\" w:after=\"80\"/><w:outlineLvl w:val=\"${n - 1}\"/></w:pPr>" +
                "<w:rPr><w:b/><w:color w:val=\"1F3A5F\"/><w:sz w:val=\"$sz\"/></w:rPr></w:style>"
        }
        zip(out, mapOf(
            "[Content_Types].xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>""",
            "_rels/.rels" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>""",
            "word/_rels/document.xml.rels" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>""",
            "word/styles.xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Arial"/><w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>""" +
                heading(1, 32) + heading(2, 28) + heading(3, 24) +
                """<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/></w:style></w:styles>""",
            "word/document.xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>$body<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr></w:body></w:document>""",
        ))
    }

    private fun writeXlsx(out: OutputStream, md: String) {
        var tabs = tables(md)
        if (tabs.isEmpty()) tabs = listOf(md.lines().filter { it.isNotBlank() }.map { listOf(it) })
        val sheetXml = tabs.mapIndexed { _, rows ->
            val sb = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>""")
            rows.forEachIndexed { r, cells ->
                sb.append("<row r=\"${r + 1}\">")
                cells.forEachIndexed { c, v ->
                    val ref = colName(c) + (r + 1)
                    val num = v.replace(",", "").trim().takeIf { it.matches(Regex("-?\\d+(\\.\\d+)?")) }
                    val style = if (r == 0 && rows.size > 1) " s=\"1\"" else ""
                    if (num != null && r > 0) sb.append("<c r=\"$ref\"><v>$num</v></c>")
                    else sb.append("<c r=\"$ref\" t=\"inlineStr\"$style><is><t xml:space=\"preserve\">${esc(v)}</t></is></c>")
                }
                sb.append("</row>")
            }
            sb.append("</sheetData></worksheet>").toString()
        }
        val files = LinkedHashMap<String, String>()
        files["[Content_Types].xml"] = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>""" +
            sheetXml.indices.joinToString("") { """<Override PartName="/xl/worksheets/sheet${it + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>""" } + "</Types>"
        files["_rels/.rels"] = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>"""
        files["xl/workbook.xml"] = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>""" +
            sheetXml.indices.joinToString("") { """<sheet name="Sheet${it + 1}" sheetId="${it + 1}" r:id="rId${it + 1}"/>""" } + "</sheets></workbook>"
        files["xl/_rels/workbook.xml.rels"] = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">""" +
            sheetXml.indices.joinToString("") { """<Relationship Id="rId${it + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${it + 1}.xml"/>""" } +
            """<Relationship Id="rId${sheetXml.size + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>"""
        files["xl/styles.xml"] = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>"""
        sheetXml.forEachIndexed { i, x -> files["xl/worksheets/sheet${i + 1}.xml"] = x }
        zip(out, files)
    }

}
