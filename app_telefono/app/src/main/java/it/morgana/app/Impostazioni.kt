package it.morgana.app

import android.content.Context
import android.net.Uri
import android.webkit.CookieManager

/** L'indirizzo del PC e il «gettone» del collegamento (lo stesso del codice di 6 cifre, salvato dalla pagina). */
object Impostazioni {
    private fun prefs(c: Context) = c.getSharedPreferences("morgana", Context.MODE_PRIVATE)

    fun server(c: Context): String =
        (prefs(c).getString("server", null)?.takeIf { it.isNotBlank() } ?: BuildConfig.SERVER).trimEnd('/')

    fun impostaServer(c: Context, indirizzo: String) {
        var s = indirizzo.trim().trimEnd('/')
        if (s.isNotEmpty() && !s.startsWith("http")) s = "https://$s"
        prefs(c).edit().putString("server", s).apply()
    }

    fun host(c: Context): String = Uri.parse(server(c)).host ?: ""

    /** Il cookie del telefono collegato (morgana_app=…), per il collegamento del servizio. */
    fun biscotto(c: Context): String? = try {
        CookieManager.getInstance().getCookie(server(c))?.takeIf { it.contains("morgana_app=") }
    } catch (e: Exception) {
        null
    }

    /**
     * Il collegamento senza Tailscale (vedi PonteNtfy e web/ponte.js): la chiave, i canali ntfy e il gettone, come li
     * ha dati il PC. Con questo l'app apre la pagina che ha dentro di sé e parla con il PC dal ponte.
     */
    fun ponte(c: Context): String? = prefs(c).getString("ponte", null)?.takeIf { PonteNtfy.leggi(it) != null }
    fun impostaPonte(c: Context, json: String): Boolean {
        if (PonteNtfy.leggi(json) == null) return false
        prefs(c).edit().putString("ponte", json).apply()
        return true
    }
    fun togliPonte(c: Context) = prefs(c).edit().remove("ponte").apply()
    /** In questa apertura il ponte non andava ma il PC rispondeva all'indirizzo di prima: si usa quello. */
    @Volatile var ponteSaltato = false
    /** L'ultima volta il ponte ha trovato il PC davvero (non basta averne le chiavi: ntfy può rifiutare i messaggi della pagina). */
    fun ponteVivo(c: Context) = prefs(c).getBoolean("ponte_vivo", false)
    fun segnaPonteVivo(c: Context, si: Boolean) = prefs(c).edit().putBoolean("ponte_vivo", si).apply()
    /** Si parte dal ponte solo se funziona, o se non c'è un'altra strada: se no ogni apertura aspetterebbe un collegamento che non arriva. */
    fun usaPonte(c: Context) = !solo(c) && !ponteSaltato && ponte(c) != null &&
        (ponteVivo(c) || server(c).isBlank() || biscotto(c) == null)

    /** Quello che la pagina dentro l'app si era tenuta (la coda per il PC, le chat, il diario): passa una volta alla pagina del PC. */
    fun daConsegnare(c: Context) = ponte(c) != null && !prefs(c).getBoolean("consegnata", false)
    fun segnaConsegnata(c: Context, si: Boolean) = prefs(c).edit().putBoolean("consegnata", si).apply()
    fun conservaConsegna(c: Context, json: String): Boolean {
        if (json.length > 4_000_000) return false
        if (json.length > 2) prefs(c).edit().putString("consegna", json).commit()
        segnaConsegnata(c, true)
        return true
    }
    fun prendiConsegna(c: Context): String? {
        val t = prefs(c).getString("consegna", null)
        if (t != null) prefs(c).edit().remove("consegna").apply()
        return t
    }

    /** Le cose salvate dalla pagina di prima (chiavi, memoria, coda): passano una volta alla pagina dell'app. */
    fun conservaTrasloco(c: Context, json: String) = prefs(c).edit().putString("trasloco", json.take(2_000_000)).apply()
    fun prendiTrasloco(c: Context): String? {
        val t = prefs(c).getString("trasloco", null)
        if (t != null) prefs(c).edit().remove("trasloco").apply()
        return t
    }

    /** Le parole che contano per l'utente (dalla pagina: nomi, posti, liste): aiutano il riconoscimento (vedi Scelta). */
    fun vocabolario(c: Context): List<String> = try {
        org.json.JSONArray(prefs(c).getString("vocabolario", "[]")).let { a -> List(a.length()) { a.getString(it) } }
    } catch (e: Exception) {
        emptyList()
    }
    fun impostaVocabolario(c: Context, json: String) {
        val lista = try { org.json.JSONArray(json) } catch (e: Exception) { return }
        val pulite = org.json.JSONArray()
        for (i in 0 until minOf(lista.length(), 150)) lista.optString(i).trim().take(40).takeIf { it.isNotEmpty() }?.let { pulite.put(it) }
        prefs(c).edit().putString("vocabolario", pulite.toString()).apply()
    }

    /** Due tocchi del tasto di accensione → Morgana ascolta. Acceso di partenza. */
    fun doppioTasto(c: Context) = prefs(c).getBoolean("doppio_tasto", true)
    fun impostaDoppioTasto(c: Context, acceso: Boolean) = prefs(c).edit().putBoolean("doppio_tasto", acceso).apply()

    /**
     * Le frasi dette a Morgana dal telefono aiutano il PC a riconoscere la voce dell'utente (vedi CopiaVoce). Accesa
     * di partenza nella versione collegata al PC; si spegne da sola se questo telefono non lo permette.
     */
    fun voceAlPc(c: Context) = !BuildConfig.AMICI && prefs(c).getBoolean("voce_al_pc", true) &&
        !prefs(c).getBoolean("copia_voce_no", false)
    fun impostaVoceAlPc(c: Context, acceso: Boolean) = prefs(c).edit().putBoolean("voce_al_pc", acceso)
        .putBoolean("copia_voce_no", false).apply()  // riaccesa a mano: si riprova anche se prima non andava
    fun copiaVoceNonVa(c: Context) = prefs(c).getBoolean("copia_voce_no", false)
    fun segnaCopiaVoceNonVa(c: Context) = prefs(c).edit().putBoolean("copia_voce_no", true).apply()
    fun copiaVoceRiuscite(c: Context) = prefs(c).getInt("copia_voce_ok", 0)
    fun segnaCopiaVoceRiuscita(c: Context) = prefs(c).edit().putInt("copia_voce_ok", copiaVoceRiuscite(c) + 1).apply()

    /** L'auto via Bluetooth: modalità guida e parcheggio da soli. Acceso di partenza (serve «Dispositivi vicini»). */
    fun auto(c: Context) = prefs(c).getBoolean("auto_bt", true)
    fun impostaAuto(c: Context, acceso: Boolean) = prefs(c).edit().putBoolean("auto_bt", acceso).apply()

    /**
     * Una parola segreta dell'app (creata una volta, resta sul telefono): le aperture fatte da Morgana stessa (notifiche,
     * widget, tasto rapido) la portano con sé; un'altra app installata non la conosce, quindi non può far caricare
     * pagine o far partire l'ascolto con i suoi comandi.
     */
    fun firma(c: Context): String {
        prefs(c).getString("firma", null)?.let { return it }
        val nuova = java.util.UUID.randomUUID().toString().replace("-", "")
        prefs(c).edit().putString("firma", nuova).apply()
        return nuova
    }

    fun firmato(c: Context, intent: android.content.Intent): android.content.Intent = intent.putExtra("firma", firma(c))

    /**
     * Come si usa l'app: «pc» = collegata a una Morgana sul PC (con il codice), «solo» = da sola sul telefono, con le
     * chiavi gratuite di chi la usa (per gli amici a cui passi l'app). null = non ancora scelto.
     */
    fun modo(c: Context): String? = if (BuildConfig.AMICI) "solo" // la versione per gli amici: sempre da sola
        else prefs(c).getString("modo", null) ?: if (biscotto(c) != null) "pc" else null // chi è già collegato resta così
    fun impostaModo(c: Context, modo: String) = prefs(c).edit().putString("modo", modo).apply()
    fun solo(c: Context) = modo(c) == "solo"

    fun permessiMostrati(c: Context) = prefs(c).getBoolean("permessi_mostrati", false)
    fun segnaPermessiMostrati(c: Context) = prefs(c).edit().putBoolean("permessi_mostrati", true).apply()

    /**
     * Il link per scaricare la versione per gli amici: quello che il PC dice (una cartella condivisa, che funziona anche
     * a PC spento) oppure la pagina di installazione del PC.
     */
    fun linkAmici(c: Context): String =
        prefs(c).getString("link_amici", null)?.takeIf { it.startsWith("https://") } ?: (server(c) + "/installa")
    fun impostaLinkAmici(c: Context, link: String) {
        if (link.startsWith("https://")) prefs(c).edit().putString("link_amici", link.take(400)).apply()
        else if (link.isEmpty()) prefs(c).edit().remove("link_amici").apply()
    }

    /** Dopo un aggiornamento rifiutato dal controllo di Android: i prossimi si fanno con il tocco su «Installa». */
    fun aggiornaAMano(c: Context) = prefs(c).getBoolean("aggiorna_a_mano", false)
    fun impostaAggiornaAMano(c: Context, si: Boolean) = prefs(c).edit().putBoolean("aggiorna_a_mano", si).apply()
    /** La versione per gli amici: «si» = si aggiorna da sola, «no» = prima chiede, "" = non l'ha ancora detto. */
    fun consensoAggiornamenti(c: Context): String = prefs(c).getString("consenso_agg", "") ?: ""
    fun impostaConsensoAggiornamenti(c: Context, si: Boolean) =
        prefs(c).edit().putString("consenso_agg", if (si) "si" else "no").apply()
    fun ultimoControllo(c: Context) = prefs(c).getLong("ultimo_controllo_agg", 0L)
    fun impostaUltimoControllo(c: Context, quando: Long) = prefs(c).edit().putLong("ultimo_controllo_agg", quando).apply()
    fun versioneAmici(c: Context) = prefs(c).getInt("versione_amici", 0)
    fun impostaVersioneAmici(c: Context, v: Int) = prefs(c).edit().putInt("versione_amici", v).apply()
}
