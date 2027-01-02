package it.morgana.app

import android.app.PendingIntent
import android.content.Intent
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import android.widget.Toast

/**
 * Il tasto «Morgana» nella tendina delle impostazioni rapide (scorri giù due volte → matita → trascinalo su):
 * un tocco e Morgana ti ascolta, da qualsiasi schermata.
 * Durante una telefonata vera (con il permesso «📵 Chiudere le telefonate») diventa «Riattacca»: un tocco e la
 * telefonata si chiude. Si guarda solo quando apri la tendina: niente batteria consumata.
 */
class Tessera : TileService() {
    private fun riattaccaPronto() = Chiamate.inTelefonata(this) && Chiamate.permesso(this)

    override fun onStartListening() {
        qsTile?.apply {
            if (riattaccaPronto()) {
                state = Tile.STATE_ACTIVE
                label = "Riattacca"
                if (Build.VERSION.SDK_INT >= 29) subtitle = "Chiude la telefonata"
            } else {
                state = Tile.STATE_INACTIVE
                label = "Morgana"
                if (Build.VERSION.SDK_INT >= 29) subtitle = null
            }
            updateTile()
        }
    }

    override fun onClick() {
        if (riattaccaPronto()) {
            val r = Chiamate.riattacca(this)
            Toast.makeText(this, r.optString("testo"), Toast.LENGTH_SHORT).show()
            onStartListening()
            return
        }
        val intent = Impostazioni.firmato(this, Intent(this, Piccola::class.java).putExtra("ascolta", true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(PendingIntent.getActivity(this, 5, intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
        } else {
            @Suppress("DEPRECATION", "StartActivityAndCollapseDeprecated")
            startActivityAndCollapse(intent)
        }
    }
}
