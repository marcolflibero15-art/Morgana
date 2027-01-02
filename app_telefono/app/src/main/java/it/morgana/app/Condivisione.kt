package it.morgana.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import java.io.ByteArrayOutputStream
import java.util.Base64

/** «Condividi → Morgana»: la foto condivisa da un'altra app, rimpicciolita (al massimo 1280 punti) e pronta per la pagina. */
object Condivisione {
    fun fotoPiccola(c: Context, uri: Uri, lato: Int = 1280): String? = try {
        val dimensioni = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        c.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, dimensioni) }
        var passo = 1
        while (maxOf(dimensioni.outWidth, dimensioni.outHeight) / (passo * 2) >= lato) passo *= 2
        val foto = c.contentResolver.openInputStream(uri)?.use {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = passo })
        } ?: return null
        val k = minOf(1f, lato.toFloat() / maxOf(foto.width, foto.height))
        val piccola = if (k < 1f) Bitmap.createScaledBitmap(foto, (foto.width * k).toInt(), (foto.height * k).toInt(), true) else foto
        val fuori = ByteArrayOutputStream()
        piccola.compress(Bitmap.CompressFormat.JPEG, 82, fuori)
        "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(fuori.toByteArray())
    } catch (e: Exception) {
        null
    }
}
