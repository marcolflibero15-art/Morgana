package it.morgana.app

/**
 * Riconosce due tocchi del tasto di accensione dagli spegnimenti/accensioni dello schermo (Android non fa leggere il
 * tasto alle app). Due cambi entro `finestra` ms = doppio tocco; poi una `pausa` per non ripartire subito.
 * Senza Android: si prova sul PC (src/test).
 */
class DoppioTocco(private val finestra: Long = 900L, private val pausa: Long = 4_000L) {
    private var ultimoCambio = Long.MIN_VALUE / 2
    private var ultimoLancio = Long.MIN_VALUE / 2

    /** Lo schermo si è spento o acceso adesso: true se è il secondo tocco di un doppio tocco. */
    fun cambio(adesso: Long, inChiamata: Boolean = false, attivo: Boolean = true): Boolean {
        val prima = ultimoCambio
        ultimoCambio = adesso
        if (!attivo || inChiamata) return false // al telefono il sensore di vicinanza accende e spegne lo schermo
        if (adesso - prima > finestra || adesso - ultimoLancio < pausa) return false
        ultimoLancio = adesso
        ultimoCambio = Long.MIN_VALUE / 2 // il terzo tocco non conta come un altro doppio
        return true
    }
}
