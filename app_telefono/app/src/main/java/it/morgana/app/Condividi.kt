package it.morgana.app

import android.app.Activity
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import android.widget.Toast
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * «📤 Passa Morgana a un amico»: parte un messaggio (WhatsApp, Telegram, SMS, Bluetooth, Quick Share…) con il link per
 * scaricarla (funziona anche a PC spento se il PC ha dato quello della cartella condivisa) e, se l'app ce l'ha, il file
 * MorganaAmici.apk. Nessun cavo: chi la riceve la installa e la usa da sola, con le sue chiavi gratuite.
 * E «Cerca con Lens»: un pezzo dello schermo passato a Google Lens.
 */
object Condividi {
    private fun autorita(c: Context) = c.packageName + ".condividi"
    const val NOME_AMICI = "MorganaAmici.apk"
    const val AGGIORNAMENTO = "aggiornamento.apk"

    /** Il file da mandare: l'app per gli amici manda sé stessa; la completa quello portato giù dal PC (se c'è). */
    fun fileAmici(c: Context): File? =
        if (BuildConfig.AMICI) File(c.applicationInfo.sourceDir) else File(c.filesDir, NOME_AMICI).takeIf { it.length() > 100_000 }

    /**
     * La completa si tiene una copia della versione per gli amici, presa dal PC quando c'è una versione nuova (solo per
     * passarla: non la installa mai). Da chiamare fuori dal filo principale.
     */
    fun preparaAmici(c: Context, versione: Int) {
        if (BuildConfig.AMICI || versione <= 0) return
        val f = File(c.filesDir, NOME_AMICI)
        if (Impostazioni.versioneAmici(c) == versione && f.length() > 100_000) return
        try {
            val r = OkHttpClient.Builder().callTimeout(3, TimeUnit.MINUTES).build()
                .newCall(Request.Builder().url(Impostazioni.server(c) + "/app/$NOME_AMICI").build()).execute()
            if (!r.isSuccessful) return
            val nuovo = File(c.filesDir, "$NOME_AMICI.nuovo")
            r.body!!.byteStream().use { dentro -> nuovo.outputStream().use { dentro.copyTo(it) } }
            if (nuovo.length() < 100_000) { nuovo.delete(); return }
            f.delete()
            if (nuovo.renameTo(f)) Impostazioni.impostaVersioneAmici(c, versione)
        } catch (e: Exception) {
            // PC non raggiungibile: si manda solo il link
        }
    }

    fun messaggio(c: Context, conFile: Boolean): String {
        val link = Impostazioni.linkAmici(c)
        return "Ti passo Morgana, la mia assistente personale: gratis, per Android. " +
            (if (conFile) "Apri il file $NOME_AMICI qui sotto e premi «Installa», oppure scaricala da qui: $link" else "Scaricala da qui: $link") +
            "\nSe il telefono avvisa «File pericoloso», «App sconosciuta» o «App bloccata»: «Scarica comunque», poi «Impostazioni» → " +
            "«Consenti da questa fonte», oppure «Altri dettagli» → «Installa comunque». Sui Samsung, se dice «Blocco automatico», " +
            "va spento una volta in Impostazioni → Sicurezza e privacy → Blocco automatico. All'apertura ti spiega come avere la " +
            "chiave gratuita (un minuto, senza carta di credito)."
    }

    fun apri(a: Activity) {
        val file = fileAmici(a)
        val invio = Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, messaggio(a, file != null))
        if (file != null) {
            invio.setType("application/vnd.android.package-archive")
                .putExtra(Intent.EXTRA_STREAM, Uri.parse("content://${autorita(a)}/$NOME_AMICI"))
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } else {
            invio.setType("text/plain")
        }
        a.startActivity(Intent.createChooser(invio, "Passa Morgana a un amico").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
    }

    /** L'aggiornamento scaricato, da far installare ad Android con il suo «Installa» (e, se serve, «Installa comunque»). */
    fun uriAggiornamento(c: Context): Uri = Uri.parse("content://${autorita(c)}/$AGGIORNAMENTO")

    /** Un pezzo dello schermo (JPEG) a Google Lens: che cos'è, dove si compra, testo da copiare o tradurre. */
    fun lens(a: Activity, jpeg: ByteArray) {
        File(a.cacheDir, "schermo.jpg").writeBytes(jpeg)
        val uri = Uri.parse("content://${autorita(a)}/schermo.jpg")
        val invio = Intent(Intent.ACTION_SEND).setType("image/jpeg").putExtra(Intent.EXTRA_STREAM, uri)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            a.startActivity(Intent(invio).setPackage("com.google.android.googlequicksearchbox"))
        } catch (e: Exception) {
            try {
                a.startActivity(Intent.createChooser(invio, "Cerca con…").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
            } catch (e2: Exception) {
                Toast.makeText(a, "Per Google Lens serve l'app Google.", Toast.LENGTH_LONG).show()
            }
        }
    }
}

/**
 * I file prestati in sola lettura all'app scelta (solo durante l'invio): l'app per gli amici, il pezzo di schermo e
 * l'aggiornamento (al programma di installazione di Android).
 */
class CondividiApk : ContentProvider() {
    private fun file(uri: Uri): File? {
        val c = context ?: return null
        return when (uri.lastPathSegment) {
            Condividi.NOME_AMICI -> Condividi.fileAmici(c)
            "schermo.jpg" -> File(c.cacheDir, "schermo.jpg").takeIf { it.exists() }
            Condividi.AGGIORNAMENTO -> File(c.cacheDir, Condividi.AGGIORNAMENTO).takeIf { it.exists() }
            else -> null
        }
    }

    override fun onCreate() = true

    override fun getType(uri: Uri) = if (uri.lastPathSegment == "schermo.jpg") "image/jpeg" else "application/vnd.android.package-archive"

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        if (mode != "r") throw SecurityException("solo lettura")
        val f = file(uri) ?: throw java.io.FileNotFoundException(uri.toString())
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY)
    }

    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, args: Array<out String>?, sort: String?): Cursor {
        val colonne = projection ?: arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)
        val f = file(uri)
        val c = MatrixCursor(colonne)
        c.addRow(colonne.map {
            when (it) {
                OpenableColumns.SIZE -> f?.length()
                OpenableColumns.DISPLAY_NAME -> uri.lastPathSegment
                else -> null
            }
        })
        return c
    }

    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun delete(uri: Uri, selection: String?, args: Array<out String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, selection: String?, args: Array<out String>?) = 0
}
