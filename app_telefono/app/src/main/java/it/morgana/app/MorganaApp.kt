package it.morgana.app

import android.app.Application
import android.content.Context
import android.util.Log
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * La «scatola nera» dell'app: se qualcosa va storto (un errore che chiude l'app, o un errore della pagina dentro
 * l'app) lo scrive in un file; al collegamento successivo il servizio lo manda al PC (morgana: app\\errori_app.txt),
 * così si capisce subito cosa sistemare.
 */
class MorganaApp : Application() {
    override fun onCreate() {
        super.onCreate()
        val prima = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { filo, errore ->
            annota(this, "CHIUSA [${filo.name}] " + Log.getStackTraceString(errore).take(4000))
            prima?.uncaughtException(filo, errore)
        }
    }

    companion object {
        private const val MASSIMO = 60_000L

        fun annota(c: Context, testo: String) {
            try {
                val f = File(c.filesDir, "errori.txt")
                if (f.exists() && f.length() > MASSIMO) f.writeText(f.readText().takeLast(20_000))
                val ora = SimpleDateFormat("dd/MM HH:mm:ss", Locale.ITALY).format(Date())
                f.appendText("$ora v${BuildConfig.VERSION_NAME} $testo\n")
            } catch (e: Exception) {
                // se non si riesce a scrivere, pazienza: l'app non deve fermarsi per questo
            }
        }

        /** Quello che c'è da mandare al PC (e il file si svuota). */
        fun prendi(c: Context): String? {
            val f = File(c.filesDir, "errori.txt")
            if (!f.exists() || f.length() == 0L) return null
            return try {
                f.readText().also { f.delete() }
            } catch (e: Exception) {
                null
            }
        }
    }
}
