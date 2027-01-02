package it.morgana.app

import android.app.Activity
import android.app.AlertDialog
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.Ringtone
import android.media.RingtoneManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator

/**
 * La suoneria delle chiamate di Morgana (promemoria con chiamata, sveglie, chiamate dal PC): una di quelle di Morgana
 * (originali, fatte apposta: res/raw/suoneria_*.ogg) o una del telefono, scelta in ⚙️ o dal menu ☰ dell'app.
 * Android non lascia cambiare il suono di un canale di notifiche già creato: ogni suoneria ha il suo canale
 * «Chiamate di Morgana» e scegliendone un'altra quello vecchio si toglie.
 */
object Suonerie {
    const val PREDEFINITA = "predefinita"           // la suoneria del telefono (come prima)
    const val SCEGLI_DAL_TELEFONO = 9               // la richiesta della scelta tra le suonerie del telefono
    private const val PREFISSO_CANALE = "chiamate_morgana_"

    /** Le suonerie di Morgana: nome del file (res/raw/suoneria_<nome>.ogg) → come si chiama. */
    val DI_MORGANA = linkedMapOf(
        "classica" to "🔔 Classica di Morgana",
        "cristallo" to "💎 Cristallo",
        "aurora" to "🌅 Aurora",
        "impulso" to "⚡ Impulso",
        "arpa" to "🎼 Arpa",
        "galassia" to "🌌 Galassia",
    )

    private fun prefs(c: Context) = c.getSharedPreferences("morgana", Context.MODE_PRIVATE)

    /** «predefinita», «morgana:<nome>» o «telefono:<indirizzo della suoneria>». */
    fun scelta(c: Context): String = prefs(c).getString("suoneria", null)?.takeIf { valida(it) } ?: PREDEFINITA

    fun valida(s: String): Boolean = s == PREDEFINITA ||
        (s.startsWith("morgana:") && s.removePrefix("morgana:") in DI_MORGANA) ||
        (s.startsWith("telefono:") && s.length > 9 && s.removePrefix("telefono:").startsWith("content://"))

    /** Il canale delle notifiche per una scelta: quello di sempre per la predefinita, uno suo per le altre. */
    fun idCanale(s: String): String = if (s == PREDEFINITA) Servizio.CANALE_CHIAMATE
        else PREFISSO_CANALE + Integer.toHexString(s.hashCode())

    fun indirizzo(c: Context, s: String = scelta(c)): Uri? = when {
        s.startsWith("morgana:") -> Uri.parse("android.resource://${c.packageName}/raw/suoneria_${s.removePrefix("morgana:")}")
        s.startsWith("telefono:") -> Uri.parse(s.removePrefix("telefono:"))
        else -> RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
    }

    fun nome(c: Context, s: String = scelta(c)): String = when {
        s.startsWith("morgana:") -> DI_MORGANA[s.removePrefix("morgana:")] ?: "Morgana"
        s.startsWith("telefono:") -> try {
            "📱 " + (RingtoneManager.getRingtone(c, indirizzo(c, s))?.getTitle(c) ?: "del telefono")
        } catch (e: Exception) {
            "📱 Del telefono"
        }
        else -> "📱 La suoneria del telefono"
    }

    /** Il canale da usare adesso per le chiamate di Morgana (creato se manca). */
    fun canale(c: Context): String {
        Servizio.canali(c)
        val s = scelta(c)
        val id = idCanale(s)
        val nm = c.getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(id) != null) return id
        // le chiamate con un'altra suoneria scelta prima: via (resta solo quella di adesso)
        for (vecchio in nm.notificationChannels) {
            if (vecchio.id.startsWith(PREFISSO_CANALE) && vecchio.id != id) nm.deleteNotificationChannel(vecchio.id)
        }
        val canale = NotificationChannel(id, "Chiamate di Morgana", NotificationManager.IMPORTANCE_HIGH)
        canale.setSound(indirizzo(c, s), AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
        canale.enableVibration(true)
        canale.vibrationPattern = longArrayOf(0, 800, 600, 800, 600, 800)
        nm.createNotificationChannel(canale)
        return id
    }

    fun imposta(c: Context, s: String) {
        if (!valida(s)) return
        prefs(c).edit().putString("suoneria", s).apply()
        if (s == PREDEFINITA) {  // tornata quella del telefono: via anche i canali delle altre
            val nm = c.getSystemService(NotificationManager::class.java)
            for (vecchio in nm.notificationChannels) if (vecchio.id.startsWith(PREFISSO_CANALE)) nm.deleteNotificationChannel(vecchio.id)
        } else {
            canale(c)
        }
    }

    // --- La suoneria che suona davanti all'app (la schermata «Morgana ti chiama» nella pagina) ----------------------
    private var suonando: Ringtone? = null
    private val h by lazy { Handler(Looper.getMainLooper()) }
    private var fermata: Runnable? = null

    /** Fa suonare la suoneria scelta (ripetuta), con la vibrazione; rispetta silenzioso e solo vibrazione. */
    @Synchronized
    fun suona(c: Context, secondi: Long = 45, s: String = scelta(c)): Boolean {
        smetti(c)
        val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val v = c.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
        if (am.ringerMode != AudioManager.RINGER_MODE_SILENT) {
            v.vibrate(VibrationEffect.createWaveform(longArrayOf(0, 800, 600, 800, 1400), 0))
        }
        if (am.ringerMode == AudioManager.RINGER_MODE_NORMAL) {
            val r = try { RingtoneManager.getRingtone(c, indirizzo(c, s)) } catch (e: Exception) { null }
                ?: RingtoneManager.getRingtone(c, RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE))
            r?.let {
                it.audioAttributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
                if (Build.VERSION.SDK_INT >= 28) it.isLooping = true
                it.play()
                suonando = it
            }
        }
        val app = c.applicationContext
        fermata = Runnable { smetti(app) }.also { h.postDelayed(it, secondi * 1000) }
        return true
    }

    @Synchronized
    fun smetti(c: Context?) {
        fermata?.let { h.removeCallbacks(it) }
        fermata = null
        try {
            suonando?.stop()
        } catch (e: Exception) {
            // già ferma
        }
        suonando = null
        c?.let { (it.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator).cancel() }
    }

    // --- La scelta ----------------------------------------------------------------------------------------------
    /** La finestra per scegliere: tocca una suoneria per sentirla (e sceglierla), «Fatto» per chiudere. */
    fun scegli(a: Activity, dopo: (() -> Unit)? = null) {
        val chiavi = listOf(PREDEFINITA) + DI_MORGANA.keys.map { "morgana:$it" } + listOf("altra")
        val attuale = scelta(a)
        val nomi = chiavi.map { k ->
            when (k) {
                PREDEFINITA -> "📱 La suoneria del telefono"
                "altra" -> if (attuale.startsWith("telefono:")) "${nome(a, attuale)} (cambia…)" else "📱 Un'altra suoneria del telefono…"
                else -> DI_MORGANA[k.removePrefix("morgana:")] ?: k
            }
        }.toTypedArray()
        val selezionata = chiavi.indexOf(if (attuale.startsWith("telefono:")) "altra" else attuale).coerceAtLeast(0)
        AlertDialog.Builder(a)
            .setTitle("🎵 Quando Morgana ti chiama")
            .setSingleChoiceItems(nomi, selezionata) { d, i ->
                val k = chiavi[i]
                if (k == "altra") {
                    smetti(a)
                    d.dismiss()
                    scegliDalTelefono(a)
                    return@setSingleChoiceItems
                }
                imposta(a, k)
                suona(a, 4, k) // l'anteprima: 4 secondi
            }
            .setPositiveButton("Fatto") { _, _ -> smetti(a); dopo?.invoke() }
            .setOnCancelListener { smetti(a) }
            .show()
    }

    private fun scegliDalTelefono(a: Activity) {
        val attuale = scelta(a)
        val i = Intent(RingtoneManager.ACTION_RINGTONE_PICKER)
            .putExtra(RingtoneManager.EXTRA_RINGTONE_TYPE, RingtoneManager.TYPE_RINGTONE)
            .putExtra(RingtoneManager.EXTRA_RINGTONE_SHOW_SILENT, false)
            .putExtra(RingtoneManager.EXTRA_RINGTONE_SHOW_DEFAULT, false)
            .putExtra(RingtoneManager.EXTRA_RINGTONE_TITLE, "Suoneria delle chiamate di Morgana")
        if (attuale.startsWith("telefono:")) i.putExtra(RingtoneManager.EXTRA_RINGTONE_EXISTING_URI, indirizzo(a, attuale))
        try {
            @Suppress("DEPRECATION")
            a.startActivityForResult(i, SCEGLI_DAL_TELEFONO)
        } catch (e: Exception) {
            android.widget.Toast.makeText(a, "Questo telefono non ha la scelta delle suonerie.", android.widget.Toast.LENGTH_LONG).show()
        }
    }

    /** La suoneria scelta tra quelle del telefono (da onActivityResult). */
    fun sceltaDalTelefono(a: Activity, data: Intent?) {
        val uri: Uri? = if (Build.VERSION.SDK_INT >= 33) data?.getParcelableExtra(RingtoneManager.EXTRA_RINGTONE_PICKED_URI, Uri::class.java)
            else @Suppress("DEPRECATION") data?.getParcelableExtra(RingtoneManager.EXTRA_RINGTONE_PICKED_URI)
        if (uri != null && uri.scheme == "content") {
            imposta(a, "telefono:$uri")
            android.widget.Toast.makeText(a, "Suoneria di Morgana: ${nome(a)}", android.widget.Toast.LENGTH_LONG).show()
        }
    }
}
