package it.morgana.app

import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.widget.Toast
import org.json.JSONObject

/** Un pulsante di una notifica di Morgana («Spegni tutto»): la richiesta va al PC come se l'avessi scritta. */
class AzioneAvviso : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        val comando = i.getStringExtra("comando")?.takeIf { it.isNotBlank() } ?: return
        (c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(i.getIntExtra("notifica", 0))
        Servizio.invia(JSONObject().put("tipo", "comando_da_telefono").put("testo", comando.take(300)))
        Toast.makeText(c, "Ok, ci penso io.", Toast.LENGTH_SHORT).show()
    }
}
