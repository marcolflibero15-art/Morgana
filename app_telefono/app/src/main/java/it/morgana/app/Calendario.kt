package it.morgana.app

import android.Manifest
import android.content.ContentUris
import android.content.Context
import android.content.pm.PackageManager
import android.provider.CalendarContract
import org.json.JSONArray
import org.json.JSONObject

/**
 * Il calendario del telefono (Google Calendar e gli altri account): gli appuntamenti dei prossimi giorni vanno al PC,
 * così il buongiorno, «cosa ho domani?» e il bentornato li conoscono. Solo lettura: Morgana non cambia niente.
 */
object Calendario {
    // i calendari delle feste li conosce già Morgana (calendario_breve): qui sarebbero doppioni
    private val DA_SALTARE = Regex("festivit|holiday|feste", RegexOption.IGNORE_CASE)

    fun permesso(c: Context) = c.checkSelfPermission(Manifest.permission.READ_CALENDAR) == PackageManager.PERMISSION_GRANTED

    /** [{titolo, inizio, fine (secondi), tutto_giorno, luogo, calendario}] dei prossimi `giorni` giorni. */
    fun eventi(c: Context, giorni: Int = 7): JSONArray {
        val elenco = JSONArray()
        if (!permesso(c)) return elenco
        val adesso = System.currentTimeMillis()
        val uri = CalendarContract.Instances.CONTENT_URI.buildUpon().also {
            ContentUris.appendId(it, adesso - 6 * 3_600_000L)
            ContentUris.appendId(it, adesso + giorni * 86_400_000L)
        }.build()
        val campi = arrayOf(CalendarContract.Instances.TITLE, CalendarContract.Instances.BEGIN, CalendarContract.Instances.END,
            CalendarContract.Instances.ALL_DAY, CalendarContract.Instances.EVENT_LOCATION,
            CalendarContract.Instances.CALENDAR_DISPLAY_NAME)
        c.contentResolver.query(uri, campi, null, null, "${CalendarContract.Instances.BEGIN} ASC")?.use { cur ->
            while (cur.moveToNext() && elenco.length() < 80) {
                val titolo = cur.getString(0)?.trim().orEmpty()
                val calendario = cur.getString(5).orEmpty()
                if (titolo.isEmpty() || DA_SALTARE.containsMatchIn(calendario)) continue
                elenco.put(JSONObject()
                    .put("titolo", titolo.take(120))
                    .put("inizio", cur.getLong(1) / 1000)
                    .put("fine", cur.getLong(2) / 1000)
                    .put("tutto_giorno", cur.getInt(3) == 1)
                    .put("luogo", cur.getString(4)?.take(80).orEmpty())
                    .put("calendario", calendario.take(40)))
            }
        }
        return elenco
    }

    /** Per il ponte e il cervello del telefono: «Domani alle 10:00 dentista; …». */
    fun aParole(c: Context, giorni: Int = 2): JSONObject {
        if (!permesso(c)) return JSONObject().put("ok", false)
            .put("testo", "Per leggere il calendario mi serve il permesso Calendario: Morgana → ☰ → ⚙️ Impostazioni → 📱 Cosa può fare sul telefono → Altri permessi.")
        val e = eventi(c, giorni)
        if (e.length() == 0) return JSONObject().put("ok", true).put("testo", "Nel calendario del telefono non c'è niente nei prossimi $giorni giorni.")
        val fmt = java.text.SimpleDateFormat("EEEE d MMMM 'alle' HH:mm", java.util.Locale.ITALY)
        val giorno = java.text.SimpleDateFormat("EEEE d MMMM", java.util.Locale.ITALY)
        val righe = (0 until e.length()).map { i ->
            val x = e.getJSONObject(i)
            val quando = java.util.Date(x.getLong("inizio") * 1000)
            (if (x.optBoolean("tutto_giorno")) giorno.format(quando) + " (tutto il giorno)" else fmt.format(quando)) +
                ": " + x.optString("titolo") + (x.optString("luogo").takeIf { it.isNotBlank() }?.let { " ($it)" } ?: "")
        }
        return JSONObject().put("ok", true).put("testo", righe.joinToString("; ") + ".").put("eventi", e)
    }
}
