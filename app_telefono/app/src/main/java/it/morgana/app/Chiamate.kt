package it.morgana.app

import android.Manifest
import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.os.Build
import android.telecom.TelecomManager
import org.json.JSONObject

/**
 * «Morgana, riattacca» / «chiudi la chiamata».
 * - La chiamata di Morgana (sveglia, promemoria, chiamata dal PC): si chiude la sua schermata e smette di squillare.
 * - Una telefonata vera: la chiude il telefono (TelecomManager.endCall), con il permesso «Rispondere alle chiamate»
 *   che l'utente accende in ⚙️ → 📵 Chiudere le telefonate.
 * Durante una telefonata vera Android dà il microfono solo alla chiamata (le altre app sentono silenzio, tranne i
 * servizi di accessibilità, che non usiamo): per questo «riattacca» si dice a Morgana sul PC, o si tocca il tasto
 * Morgana nelle impostazioni rapide, che durante una telefonata diventa «Riattacca».
 */
object Chiamate {
    /** Il permesso per chiudere le telefonate (Android 9 e dopo). */
    fun permesso(c: Context): Boolean = Build.VERSION.SDK_INT >= 28 &&
        c.checkSelfPermission(Manifest.permission.ANSWER_PHONE_CALLS) == PackageManager.PERMISSION_GRANTED

    /** C'è una telefonata vera (in corso o che squilla)? Si vede dal modo dell'audio: nessun permesso serve. */
    fun inTelefonata(c: Context): Boolean {
        val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        return am.mode == AudioManager.MODE_IN_CALL || am.mode == AudioManager.MODE_RINGTONE
    }

    /** La chiamata di Morgana: via le notifiche che squillano e la schermata nelle pagine aperte. true se trovata. */
    fun chiudiMorgana(c: Context): Boolean {
        val nm = c.getSystemService(NotificationManager::class.java)
        var trovata = false
        try {
            for (n in nm.activeNotifications) {
                if (n.notification.category == Notification.CATEGORY_CALL) {
                    nm.cancel(n.tag, n.id)
                    trovata = true
                }
            }
        } catch (e: Exception) {
            // elenco non leggibile: si tolgono almeno quelle note
            nm.cancel(Servizio.ID_CHIAMATA)
        }
        Suonerie.smetti(c)
        Principale.allaPagina("window.morganaDaApp&&morganaDaApp.riattacca&&morganaDaApp.riattacca()")
        Piccola.allaPagina("window.morganaDaApp&&morganaDaApp.riattacca&&morganaDaApp.riattacca()")
        return trovata
    }

    fun riattacca(c: Context): JSONObject {
        val dellaMorgana = chiudiMorgana(c)
        val vera = inTelefonata(c)
        if (!vera) {
            return if (dellaMorgana) esito("Ho chiuso la chiamata.") else esito("Non sei in una telefonata.", false)
        }
        if (!permesso(c)) {
            return esito("Per chiudere le telefonate mi serve il permesso: apri Morgana → ⚙️ → «📵 Chiudere le telefonate».", false)
        }
        val chiusa = try {
            @Suppress("DEPRECATION")
            c.getSystemService(TelecomManager::class.java).endCall()
        } catch (e: SecurityException) {
            false
        } catch (e: Exception) {
            false
        }
        return if (chiusa) esito("Fatto, ho chiuso la telefonata.")
        else esito("Il telefono non mi ha lasciato chiudere la telefonata: chiudila tu dal tasto rosso.", false)
    }

    private fun esito(testo: String, ok: Boolean = true) = JSONObject().put("ok", ok).put("testo", testo)
}
