package it.morgana.app

import android.content.ContentValues
import android.content.Context
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.util.Base64

/** Le immagini e i video di Morgana nella Galleria del telefono (album «Morgana»). Non serve nessun permesso: sono file dell'app. */
object Salvataggi {
    private val TIPI = mapOf("image/jpeg" to "jpg", "image/png" to "png", "image/webp" to "webp", "video/mp4" to "mp4", "video/webm" to "webm")

    /** Un nome semplice, con la terminazione giusta per quel tipo (mai percorsi o altri tipi di file). */
    fun nomeBuono(nome: String, tipo: String): String? {
        val fine = TIPI[tipo] ?: return null
        val pulito = nome.substringBeforeLast('.').replace(Regex("[^\\p{L}\\p{N} _-]"), " ").replace(Regex("\\s+"), " ").trim().take(60)
        return "${pulito.ifBlank { "Morgana" }}.$fine"
    }

    fun nellaGalleria(c: Context, nome: String, tipo: String, base64: String): String {
        val file = nomeBuono(nome, tipo) ?: return ""
        if (Build.VERSION.SDK_INT < 29 || base64.length > 42_000_000) return "" // prima di Android 10 servirebbe un permesso: si usa il browser
        val video = tipo.startsWith("video/")
        val raccolta = if (video) MediaStore.Video.Media.EXTERNAL_CONTENT_URI else MediaStore.Images.Media.EXTERNAL_CONTENT_URI
        val dati = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, file)
            put(MediaStore.MediaColumns.MIME_TYPE, tipo)
            put(MediaStore.MediaColumns.RELATIVE_PATH, (if (video) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_PICTURES) + "/Morgana")
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val uri = try { c.contentResolver.insert(raccolta, dati) } catch (e: Exception) { null } ?: return ""
        return try {
            c.contentResolver.openOutputStream(uri)!!.use { it.write(Base64.decode(base64, Base64.DEFAULT)) }
            c.contentResolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
            if (video) "Salvato nella Galleria, album Morgana" else "Salvata nella Galleria, album Morgana"
        } catch (e: Exception) {
            try { c.contentResolver.delete(uri, null, null) } catch (e2: Exception) { /* resta nascosto */ }
            ""
        }
    }
}
