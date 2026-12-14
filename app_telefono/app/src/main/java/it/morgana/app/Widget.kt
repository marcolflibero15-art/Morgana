package it.morgana.app

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Il widget di Morgana per la schermata Home (tieni premuto sulla Home → Widget → Morgana): il prossimo appuntamento
 * del calendario del telefono e il 🎙️ per parlarle subito. Si aggiorna da solo (ogni mezz'ora e quando cambia il
 * calendario).
 */
class Widget : AppWidgetProvider() {
    override fun onUpdate(c: Context, manager: AppWidgetManager, ids: IntArray) = aggiorna(c)

    companion object {
        fun aggiorna(c: Context) {
            val manager = AppWidgetManager.getInstance(c)
            val ids = manager.getAppWidgetIds(ComponentName(c, Widget::class.java))
            if (ids.isEmpty()) return
            val v = RemoteViews(c.packageName, R.layout.widget_morgana)
            v.setTextViewText(R.id.widget_testo, prossimo(c))
            val apri = PendingIntent.getActivity(c, 60, Intent(c, Principale::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            val parla = PendingIntent.getActivity(c, 61, Impostazioni.firmato(c, Intent(c, Piccola::class.java).putExtra("ascolta", true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            v.setOnClickPendingIntent(R.id.widget_corpo, apri)
            v.setOnClickPendingIntent(R.id.widget_parla, parla)
            manager.updateAppWidget(ids, v)
        }

        /** «Oggi 15:00 · Dentista» oppure, senza appuntamenti, l'invito a parlarle. */
        private fun prossimo(c: Context): String {
            if (!Calendario.permesso(c)) return "Tocca 🎙️ e parlami"
            val adesso = System.currentTimeMillis() / 1000
            val eventi = try { Calendario.eventi(c, 3) } catch (e: Exception) { return "Tocca 🎙️ e parlami" }
            for (i in 0 until eventi.length()) {
                val e = eventi.getJSONObject(i)
                if (e.optLong("fine") < adesso) continue
                val inizio = Date(e.optLong("inizio") * 1000)
                val oggi = SimpleDateFormat("yyyyMMdd", Locale.ITALY)
                val giorno = when (oggi.format(inizio)) {
                    oggi.format(Date()) -> "Oggi"
                    oggi.format(Date(System.currentTimeMillis() + 86_400_000L)) -> "Domani"
                    else -> SimpleDateFormat("EEE d", Locale.ITALY).format(inizio).replaceFirstChar { it.uppercase() }
                }
                val ora = if (e.optBoolean("tutto_giorno")) "" else " " + SimpleDateFormat("HH:mm", Locale.ITALY).format(inizio)
                return "$giorno$ora · ${e.optString("titolo")}"
            }
            return "Niente in agenda: tocca 🎙️ e parlami"
        }
    }
}
