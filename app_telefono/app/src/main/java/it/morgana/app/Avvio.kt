package it.morgana.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Dopo l'accensione del telefono (o un aggiornamento dell'app) il collegamento al PC riparte da solo. */
class Avvio : BroadcastReceiver() {
    override fun onReceive(c: Context, intent: Intent) {
        Luoghi.registra(c) // Android dimentica il cerchio di casa a ogni riaccensione
        Promemoria.programma(c) // e le sveglie dei promemoria
        Guardiano.aggiorna(c) // il guardiano della Plancia, se l'utente l'ha acceso
        if (intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            Aggiornamento.avvisa(c, "Morgana aggiornata", "Ora sei alla versione ${BuildConfig.VERSION_NAME}: tutto come prima, già collegata.", null)
        }
        if (Impostazioni.biscotto(c) != null) {
            try {
                Servizio.avvia(c)
            } catch (e: Exception) {
                // alcuni telefoni non lo permettono subito: riparte alla prima apertura dell'app
            }
        }
    }
}
