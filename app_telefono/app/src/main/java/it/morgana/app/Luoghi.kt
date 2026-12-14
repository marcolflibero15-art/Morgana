package it.morgana.app

import android.Manifest
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.LocationManager
import org.json.JSONArray
import org.json.JSONObject

/**
 * Casa e luoghi: «questa è casa mia», poi il telefono sa quando arrivi o esci (un cerchio di 150 metri,
 * lo controlla Android). All'arrivo e all'uscita: i promemoria «quando arrivo a casa…» / «quando esco…» e un
 * messaggio al PC (che ti accoglie, o ti dice se hai lasciato accese le luci).
 */
object Luoghi {
    private const val RAGGIO = 150f
    private const val AZIONE = "it.morgana.app.CASA"
    const val CALMA_MS = 5 * 60_000L // al confine del cerchio il GPS «balla»: un cambio vero ogni 5 minuti al massimo

    private fun prefs(c: Context) = c.getSharedPreferences("morgana", Context.MODE_PRIVATE)
    private fun esito(testo: String, ok: Boolean = true) = JSONObject().put("ok", ok).put("testo", testo)

    fun casa(c: Context): JSONObject? = prefs(c).getString("casa", null)?.let { JSONObject(it) }

    /** «Questa è casa mia»: la posizione di adesso diventa casa. Da chiamare fuori dal filo principale. */
    fun impostaCasa(c: Context): JSONObject {
        val p = Azioni.posizione(c)
        if (!p.optBoolean("ok")) return p
        prefs(c).edit().putString("casa", JSONObject().put("lat", p.getDouble("lat")).put("lon", p.getDouble("lon"))
            .put("indirizzo", p.optString("indirizzo")).toString()).putString("casa_stato", "dentro").apply()
        val sorvegliata = registra(c)
        return esito("Ho segnato casa: ${p.optString("indirizzo")}." + if (sorvegliata) " Quando arrivi o esci me ne accorgo."
            else " Per accorgermi quando arrivi o esci accendi «🏠 Casa e luoghi» (posizione sempre).")
    }

    /** Chiede ad Android di avvisare entrando o uscendo dal cerchio di casa (va rifatto dopo ogni riaccensione). */
    fun registra(c: Context): Boolean {
        val casa = casa(c) ?: return false
        if (c.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) return false
        val lm = c.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val pi = PendingIntent.getBroadcast(c, 41, Intent(c, Arrivo::class.java).setAction(AZIONE),
            PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return try {
            lm.removeProximityAlert(pi)
            lm.addProximityAlert(casa.getDouble("lat"), casa.getDouble("lon"), RAGGIO, -1, pi)
            true
        } catch (e: SecurityException) {
            false
        }
    }

    fun promemoria(c: Context): JSONArray = JSONArray(prefs(c).getString("promemoria_luoghi", "[]"))

    /** «Ricordami di prendere l'ombrello quando esco di casa» (quando = arrivo | uscita). */
    fun aggiungiPromemoria(c: Context, testo: String, quando: String): JSONObject {
        if (testo.isBlank()) return esito("Cosa devo ricordarti?", false)
        val momento = if (quando.startsWith("usc") || quando.startsWith("esc")) "uscita" else "arrivo"
        val elenco = promemoria(c).put(JSONObject().put("testo", testo.trim()).put("quando", momento))
        prefs(c).edit().putString("promemoria_luoghi", elenco.toString()).apply()
        val senzaCasa = if (casa(c) == null) " Prima però dimmi «questa è casa mia» quando sei a casa." else ""
        return esito("Va bene: te lo ricordo quando ${if (momento == "uscita") "esci di casa" else "arrivi a casa"}.$senzaCasa")
    }

    /** «Prendi l'ombrello» se a casa piove nelle prossime 8 ore (open-meteo, gratis e senza chiavi); null se non serve. */
    fun ombrello(c: Context): String? {
        val casa = prefs(c).getString("casa", null)?.let { JSONObject(it) } ?: return null
        return try {
            val u = java.net.URL("https://api.open-meteo.com/v1/forecast?latitude=${casa.getDouble("lat")}" +
                "&longitude=${casa.getDouble("lon")}&hourly=precipitation_probability&forecast_hours=8&timezone=auto")
            val conn = (u.openConnection() as java.net.HttpURLConnection).apply { connectTimeout = 8000; readTimeout = 8000 }
            val j = JSONObject(conn.inputStream.bufferedReader().use { it.readText() }).getJSONObject("hourly")
            val ore = j.getJSONArray("time")
            val prob = j.getJSONArray("precipitation_probability")
            for (k in 0 until prob.length()) {
                val p = prob.optInt(k, 0)
                if (p >= 50) {
                    val quando = if (k == 0) "piove già" else "verso le ${ore.getString(k).substringAfter('T').take(5)} arriva la pioggia"
                    return "Prendi l'ombrello: $quando ($p%)."
                }
            }
            null
        } catch (e: Exception) {
            null
        }
    }

    /** Entrato o uscito: i promemoria di quel momento (che poi si tolgono). null = cambio da ignorare (GPS che balla). */
    fun scatta(c: Context, entrato: Boolean, adesso: Long = System.currentTimeMillis()): List<String>? {
        val p = prefs(c)
        val stato = if (entrato) "dentro" else "fuori"
        if (p.getString("casa_stato", "") == stato) return null
        if (adesso - p.getLong("casa_quando", 0) < CALMA_MS) return null
        p.edit().putString("casa_stato", stato).putLong("casa_quando", adesso).apply()
        val momento = if (entrato) "arrivo" else "uscita"
        val tutti = promemoria(c)
        val restano = JSONArray()
        val ora = mutableListOf<String>()
        for (i in 0 until tutti.length()) {
            val x = tutti.getJSONObject(i)
            if (x.optString("quando") == momento) ora += x.optString("testo") else restano.put(x)
        }
        p.edit().putString("promemoria_luoghi", restano.toString()).apply()
        return ora
    }
}

/** Android avvisa: entrato o uscito dal cerchio di casa. */
class Arrivo : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        val entrato = i.getBooleanExtra(LocationManager.KEY_PROXIMITY_ENTERING, false)
        val testi = Luoghi.scatta(c, entrato) ?: return
        val nm = c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        Servizio.canali(c)
        testi.forEachIndexed { n, testo ->
            nm.notify(500 + n, Notification.Builder(c, Servizio.CANALE_AVVISI)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(if (entrato) "🏠 Sei a casa" else "🚪 Sei uscito")
                .setContentText(testo)
                .setStyle(Notification.BigTextStyle().bigText(testo))
                .setAutoCancel(true)
                .build())
        }
        Servizio.invia(JSONObject().put("tipo", "luogo").put("luogo", "casa").put("entrato", entrato)
            .put("promemoria", JSONArray(testi)))
        // uscendo, se piove nelle prossime ore: «prendi l'ombrello» (con il PC collegato lo dice lui)
        if (!entrato && !Servizio.connesso) {
            val r = goAsync()
            Thread {
                try {
                    Luoghi.ombrello(c)?.let { testo ->
                        nm.notify(520, Notification.Builder(c, Servizio.CANALE_AVVISI)
                            .setSmallIcon(android.R.drawable.ic_dialog_info)
                            .setContentTitle("☔ Morgana")
                            .setContentText(testo)
                            .setStyle(Notification.BigTextStyle().bigText(testo))
                            .setAutoCancel(true)
                            .build())
                    }
                } finally {
                    r.finish()
                }
            }.start()
        }
    }
}
