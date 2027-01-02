package it.morgana.app

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar

/**
 * I promemoria e le «chiamate» di Morgana suonano dal telefono stesso, con la sveglia di Android: anche ad app chiusa,
 * a PC spento e dopo una riaccensione.
 * - quelli fatti sul PC arrivano dal PC (la lista dei prossimi 30 giorni): se all'ora giusta il PC è collegato ci pensa
 *   lui (a voce sul PC, e sul telefono se sei via), se no suona il telefono;
 * - quelli fatti dal telefono suonano sempre dal telefono (il PC li riceve dopo, già detti).
 * «Chiamami alle 8» squilla come una telefonata: rispondi e Morgana te lo dice a voce, e puoi risponderle.
 */
object Promemoria {
    private const val PREFS = "promemoria"
    const val CANALE = "promemoria"
    private const val AZIONE = "it.morgana.app.PROMEMORIA"
    const val RIFIUTA = "it.morgana.app.PROMEMORIA_RIFIUTA"
    const val RIMANDA = "it.morgana.app.PROMEMORIA_RIMANDA"
    private const val MASSIMO = 60 // sveglie programmate insieme (le più vicine)
    private val RIPETI = setOf("giorno", "feriali", "settimana", "due_settimane", "mese", "anno")

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** Lo stesso promemoria ha la stessa chiave sul PC e sul telefono: minuto + parole del testo. */
    fun chiave(testo: String, quandoMs: Long): String =
        "${quandoMs / 60_000}|" + testo.removePrefix("📞 ").lowercase().replace(Regex("[^\\p{L}\\p{N}]+"), " ").trim()

    /** Le parole che contano (come sul PC): «📞 Pallavolo (fino alle 23:00)» → {pallavolo}. */
    fun parole(testo: String): Set<String> = testo.removePrefix("📞 ").lowercase().replace(Regex("\\([^)]*\\)"), " ")
        .split(Regex("[^\\p{L}\\p{N}_]+")).filter { it.isNotBlank() }.toSet()

    /** Lo stesso promemoria scritto in due modi («Pallavolo» e «Pallavolo (fino alle 23:00)»), entro un minuto. */
    fun stesso(testoA: String, quandoA: Long, testoB: String, quandoB: Long): Boolean {
        if (kotlin.math.abs(quandoA - quandoB) > 61_000) return false
        val a = parole(testoA)
        val b = parole(testoB)
        return a.isNotEmpty() && b.isNotEmpty() && (b.containsAll(a) || a.containsAll(b))
    }

    private fun stesso(a: JSONObject, b: JSONObject) =
        stesso(a.optString("testo"), a.optLong("quando"), b.optString("testo"), b.optLong("quando"))

    private fun lista(c: Context): MutableList<JSONObject> {
        val a = try { JSONArray(prefs(c).getString("lista", "[]")) } catch (e: Exception) { JSONArray() }
        return MutableList(a.length()) { a.getJSONObject(it) }
    }

    private fun salva(c: Context, l: List<JSONObject>) {
        prefs(c).edit().putString("lista", JSONArray(l).toString()).apply()
    }

    private fun voce(testo: String, quandoMs: Long, ripeti: String, chiamata: Boolean, origine: String) = JSONObject()
        .put("chiave", chiave(testo, quandoMs)).put("testo", testo.take(200)).put("quando", quandoMs)
        .put("ripeti", if (ripeti in RIPETI) ripeti else "").put("chiamata", chiamata).put("origine", origine)

    /** La lista mandata dal PC: sostituisce quella vecchia del PC (quelli cancellati sul PC spariscono anche qui). */
    @Synchronized
    fun daPc(c: Context, arr: JSONArray?) {
        arr ?: return
        val dalPc = (0 until arr.length()).mapNotNull { i ->
            val p = arr.optJSONObject(i) ?: return@mapNotNull null
            val testo = p.optString("testo").trim()
            val quando = (p.optDouble("quando", 0.0) * 1000).toLong()
            if (testo.isEmpty() || quando <= 0) null
            else voce(testo, quando, p.optString("ripeti"), p.optBoolean("chiamata"), "pc")
        }
        val chiaviPc = dalPc.map { it.getString("chiave") }.toSet()
        // quelli fatti qui restano finché il PC non li conosce (allora diventano «del PC»); anche se il PC li ha
        // scritti in un altro modo («Pallavolo (fino alle 23:00)»): se no il telefono squillava due volte
        val locali = lista(c).filter { v ->
            v.optString("origine") == "telefono" && v.getString("chiave") !in chiaviPc && dalPc.none { stesso(it, v) }
        }
        salva(c, dalPc + locali)
        programma(c)
    }

    /** Un promemoria messo dal telefono (a PC spento o con Morgana chiusa sul PC). */
    @Synchronized
    fun aggiungi(c: Context, testo: String, quandoMs: Long, ripeti: String, chiamata: Boolean): Boolean {
        if (testo.isBlank() || quandoMs < System.currentTimeMillis() - 60_000) return false
        val nuova = voce(testo.trim(), quandoMs, ripeti, chiamata, "telefono")
        val vecchia = lista(c)
        if (vecchia.any { it.optString("origine") == "pc" && stesso(it, nuova) }) return true // c'è già (dal PC)
        val l = vecchia.filter { it.getString("chiave") != nuova.getString("chiave") }.toMutableList()
        l += nuova
        salva(c, l)
        programma(c)
        return true
    }

    /**
     * «Cancella il promemoria del dentista» detto al telefono: toglie dalla sveglia quelli con le stesse parole (mai più
     * di tre: una frase troppo vaga non toglie niente). Quanti ne ha tolti. Al PC lo porta la pagina (memoria condivisa).
     */
    @Synchronized
    fun togli(c: Context, testo: String): Int {
        val cercate = parole(testo)
        if (cercate.isEmpty()) return 0
        val adesso = System.currentTimeMillis()
        val l = lista(c)
        val via = l.filter { v ->
            val p = parole(v.optString("testo"))
            v.optLong("quando") > adesso - 600_000 && p.isNotEmpty() && (p.containsAll(cercate) || cercate.containsAll(p))
        }
        if (via.isEmpty() || via.size > 3) return 0
        salva(c, l - via.toSet())
        programma(c)
        return via.size
    }

    /** Toglie le sveglie vecchie e mette quelle della lista (le più vicine). Anche dopo una riaccensione. */
    @Synchronized
    fun programma(c: Context) {
        val am = c.getSystemService(AlarmManager::class.java)
        val p = prefs(c)
        for (codice in (p.getString("programmate", "") ?: "").split(",").filter { it.isNotBlank() }) {
            am.cancel(sveglia(c, codice))
        }
        val adesso = System.currentTimeMillis()
        val l = lista(c).filter { it.getLong("quando") > adesso - 120_000 || it.optString("ripeti").isNotEmpty() }
        salva(c, l)
        val messe = mutableListOf<String>()
        for (v in l.sortedBy { it.getLong("quando") }.take(MASSIMO)) {
            val codice = v.getString("chiave").hashCode().toString()
            val quando = maxOf(v.getLong("quando"), adesso + 1_000)
            val pi = sveglia(c, codice, v.getString("chiave"))
            try {
                if (Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()) {
                    am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, pi)
                } else {
                    am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, pi) // senza il permesso: entro qualche minuto
                }
                messe += codice
            } catch (e: SecurityException) {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, pi)
                messe += codice
            }
        }
        p.edit().putString("programmate", messe.joinToString(",")).apply()
    }

    private fun sveglia(c: Context, codice: String, chiave: String = ""): PendingIntent =
        PendingIntent.getBroadcast(c, codice.toInt(), Intent(c, Sveglia::class.java).setAction(AZIONE)
            .setData(Uri.parse("morgana://promemoria/$codice")).putExtra("chiave", chiave),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    /** L'ora di un promemoria: suona (o lo lascia al PC, se è suo e il PC c'è), poi prepara la volta dopo. */
    @Synchronized
    fun scattato(c: Context, chiave: String) {
        val l = lista(c)
        val v = l.firstOrNull { it.getString("chiave") == chiave } ?: return
        l.remove(v)
        val ripeti = v.optString("ripeti")
        if (ripeti.isNotEmpty()) prossima(v.getLong("quando"), ripeti)?.let { dopo ->
            l += voce(v.getString("testo"), dopo, ripeti, v.optBoolean("chiamata"), v.optString("origine"))
        }
        salva(c, l)
        programma(c)
        // quelli del PC, con il PC collegato: li dice lui (a voce sul PC, e qui se sei via), niente doppioni
        if (v.optString("origine") == "pc" && Servizio.connesso) return
        suona(c, v.getString("testo"), v.optBoolean("chiamata"), chiave)
        Servizio.invia(JSONObject().put("tipo", "promemoria_detto").put("testo", v.getString("testo"))
            .put("quando", v.getLong("quando") / 1000.0)) // al PC (anche dopo, se è spento): così non lo ripete
    }

    /** Dalla pagina (il cervello del telefono): {"testo", "quando" in secondi, "ripeti", "chiamata"}. */
    fun daPagina(c: Context, json: String): Boolean {
        val j = try { JSONObject(json) } catch (e: Exception) { return false }
        return aggiungi(c, j.optString("testo").take(200), (j.optDouble("quando", 0.0) * 1000).toLong(),
            j.optString("ripeti"), j.optBoolean("chiamata"))
    }

    /** «Tra 10 minuti» dalla notifica. */
    fun rimanda(c: Context, testo: String, chiamata: Boolean, minuti: Int = 10) {
        aggiungi(c, testo, System.currentTimeMillis() + minuti * 60_000L, "", chiamata)
    }

    fun prossima(quandoMs: Long, ripeti: String): Long? {
        val d = Calendar.getInstance().apply { timeInMillis = quandoMs }
        val adesso = System.currentTimeMillis()
        repeat(1000) {
            when (ripeti) {
                "giorno" -> d.add(Calendar.DAY_OF_MONTH, 1)
                "feriali" -> do d.add(Calendar.DAY_OF_MONTH, 1) while (d.get(Calendar.DAY_OF_WEEK) == Calendar.SATURDAY ||
                    d.get(Calendar.DAY_OF_WEEK) == Calendar.SUNDAY)
                "settimana" -> d.add(Calendar.WEEK_OF_YEAR, 1)
                "due_settimane" -> d.add(Calendar.WEEK_OF_YEAR, 2)
                "mese" -> d.add(Calendar.MONTH, 1)
                "anno" -> d.add(Calendar.YEAR, 1)
                else -> return null
            }
            if (d.timeInMillis > adesso) return d.timeInMillis
        }
        return null
    }

    private const val CANALE_SCRITTI = "promemoria_scritti"

    fun canali(c: Context) {
        val nm = c.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CANALE, "Promemoria di Morgana", NotificationManager.IMPORTANCE_HIGH))
        nm.createNotificationChannel(NotificationChannel(CANALE_SCRITTI, "Chiamate perse di Morgana", NotificationManager.IMPORTANCE_LOW))
    }

    /** La versione piccola che si apre e te lo dice (a voce), pronta ad ascoltarti. */
    private fun apri(c: Context, testo: String, chiamata: Boolean, squilla: Boolean, chiave: String, codice: Int): PendingIntent =
        PendingIntent.getActivity(c, codice, Impostazioni.firmato(c, Intent(c, Piccola::class.java)
            .setData(Uri.parse("morgana://promemoria/$codice"))
            .putExtra("promemoria", testo).putExtra("chiamata", chiamata).putExtra("squilla", squilla)
            .putExtra("chiave_promemoria", chiave).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun azione(c: Context, azione: String, testo: String, chiamata: Boolean, codice: Int): PendingIntent =
        PendingIntent.getBroadcast(c, codice, Intent(c, Sveglia::class.java).setAction(azione)
            .setData(Uri.parse("morgana://promemoria/$azione/$codice"))
            .putExtra("testo", testo).putExtra("chiamata", chiamata).putExtra("notifica", codice),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    fun idNotifica(chiave: String) = 5000 + (chiave.hashCode() and 0xFFFF)

    private fun suona(c: Context, testo: String, chiamata: Boolean, chiave: String) {
        Servizio.canali(c)
        canali(c)
        val nm = c.getSystemService(NotificationManager::class.java)
        val id = idNotifica(chiave)
        val b = Notification.Builder(c, if (chiamata) Suonerie.canale(c) else CANALE)  // (con la suoneria scelta)
            .setContentText(testo)
            .setStyle(Notification.BigTextStyle().bigText(testo))
            .setAutoCancel(true)
            .addAction(Notification.Action.Builder(null, "⏰ Tra 10 minuti", azione(c, RIMANDA, testo, chiamata, id + 1)).build())
        if (chiamata) {
            // squilla come una telefonata: a schermo spento compare la chiamata, se no la notifica con «Rispondi»
            b.setSmallIcon(android.R.drawable.sym_call_incoming)
                .setContentTitle("📞 Morgana ti sta chiamando")
                .setCategory(Notification.CATEGORY_CALL)
                .setFullScreenIntent(apri(c, testo, true, true, chiave, id + 2), true)
                .setContentIntent(apri(c, testo, true, false, chiave, id + 3))
                .setTimeoutAfter(60_000)
                .addAction(Notification.Action.Builder(null, "✅ Rispondi", apri(c, testo, true, false, chiave, id + 4)).build())
                .addAction(Notification.Action.Builder(null, "✖ Rifiuta", azione(c, RIFIUTA, testo, true, id + 5)).build())
            val n = b.build()
            n.flags = n.flags or Notification.FLAG_INSISTENT // suona finché non rispondi (al massimo un minuto)
            nm.notify(id, n)
            // e resta scritta: se non rispondi, il promemoria non si perde
            nm.notify(id + 6, Notification.Builder(c, CANALE_SCRITTI)
                .setSmallIcon(android.R.drawable.sym_call_missed)
                .setContentTitle("📞 Morgana ti ha chiamato")
                .setContentText(testo)
                .setStyle(Notification.BigTextStyle().bigText(testo))
                .setContentIntent(apri(c, testo, true, false, chiave, id + 7))
                .setAutoCancel(true)
                .build())
        } else {
            b.setSmallIcon(android.R.drawable.ic_lock_idle_alarm)
                .setContentTitle("⏰ Promemoria")
                .setCategory(Notification.CATEGORY_REMINDER)
                .setContentIntent(apri(c, testo, false, false, chiave, id + 3))
            nm.notify(id, b.build())
        }
    }

    /**
     * Una chiamata di Morgana adesso (il guardiano dei video brevi). Se Android lascia aprire Morgana da sola (permesso
     * «aprire le app da sola», o Morgana è la Home) la chiamata compare subito e squilla dalla pagina; se no squilla la
     * notifica, come i promemoria.
     */
    fun chiamaSubito(c: Context, testo: String) {
        val chiave = chiave(testo, System.currentTimeMillis())
        if (android.provider.Settings.canDrawOverlays(c) || Plancia.eCasa(c)) {
            try {
                c.startActivity(Impostazioni.firmato(c, Intent(c, Piccola::class.java)
                    .setData(Uri.parse("morgana://promemoria/subito/${chiave.hashCode()}"))
                    .putExtra("promemoria", testo).putExtra("chiamata", true).putExtra("squilla", true)
                    .putExtra("chiave_promemoria", chiave).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)))
                return
            } catch (e: Exception) {
                // non ha voluto: squilla la notifica
            }
        }
        suona(c, testo, true, chiave)
    }

    /** Hai risposto (o l'hai aperta): via le notifiche di quella chiamata. */
    fun risposto(c: Context, chiave: String) {
        val nm = c.getSystemService(NotificationManager::class.java)
        val id = idNotifica(chiave)
        nm.cancel(id)
        nm.cancel(id + 6)
    }
}

/** La sveglia di un promemoria, e i pulsanti delle sue notifiche (rimanda, rifiuta). */
class Sveglia : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        when (i.action) {
            Promemoria.RIFIUTA -> {
                val n = i.getIntExtra("notifica", 0) - 5
                val nm = c.getSystemService(NotificationManager::class.java)
                nm.cancel(n)
                nm.cancel(n + 6)
            }
            Promemoria.RIMANDA -> {
                val n = i.getIntExtra("notifica", 0) - 1
                val nm = c.getSystemService(NotificationManager::class.java)
                nm.cancel(n)
                nm.cancel(n + 6)
                Promemoria.rimanda(c, i.getStringExtra("testo").orEmpty(), i.getBooleanExtra("chiamata", false))
            }
            else -> {
                val r = goAsync()
                Thread {
                    try {
                        Promemoria.scattato(c, i.getStringExtra("chiave").orEmpty())
                    } finally {
                        r.finish()
                    }
                }.start()
            }
        }
    }
}
