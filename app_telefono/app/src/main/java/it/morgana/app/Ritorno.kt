package it.morgana.app

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock

/**
 * La sveglia del collegamento con il PC. Con lo schermo spento Android addormenta l'app, e i tentativi di ricollegarsi si
 * fermano anche per mezz'ora: ogni quarto d'ora questa la sveglia un attimo, così le domande e gli avvisi del PC arrivano.
 */
class Ritorno : BroadcastReceiver() {

    companion object {
        private const val OGNI_MS = 15 * 60_000L

        private fun intento(c: Context): PendingIntent = PendingIntent.getBroadcast(c, 41, Intent(c, Ritorno::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

        fun metti(c: Context) {
            c.getSystemService(AlarmManager::class.java)
                .setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + OGNI_MS, intento(c))
        }

        fun togli(c: Context) = c.getSystemService(AlarmManager::class.java).cancel(intento(c))
    }

    override fun onReceive(c: Context, i: Intent) = Servizio.controlla(c)
}
