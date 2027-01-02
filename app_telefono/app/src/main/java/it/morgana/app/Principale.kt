package it.morgana.app

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.KeyguardManager
import android.app.role.RoleManager
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.Toast
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * L'app: l'interfaccia di Morgana (la stessa del telefono, sempre aggiornata dal PC) dentro una finestra tutta sua,
 * senza browser intorno, più le funzioni vere del telefono attraverso il «ponte» (window.MorganaApp).
 * Il ponte risponde solo alla pagina di Morgana: serve la chiave messa nella pagina principale (le pagine isolate
 * dentro, come i progetti creati da Morgana, non la vedono) e l'indirizzo deve essere quello del PC.
 */
class Principale : Activity() {

    companion object {
        @Volatile var visibile = false
        private const val PERMESSI_MEDIA = 5
        private const val PERMESSI_ELENCO = 6
        private const val SCEGLI_FILE = 7
        private const val PERMESSO_ASCOLTO = 8
        // dalla pagina solo azioni che non contattano altre persone: chiamate, SMS e risposte passano dal PC (con il
        // «sì» dell'utente) o dai pulsanti che si toccano
        private val DALLA_PAGINA = setOf("info", "apri_app", "naviga", "apri_link", "musica", "musica_cerca", "volume", "torcia",
            "sveglia", "timer", "batteria", "notifiche", "trova", "posizione", "parcheggio", "copia", "casa_qui",
            "ricorda_luogo", "calendario", "silenzioso", "contatto", "riattacca")
        // queste aspettano la posizione (qualche secondo): mai sul filo principale
        val LENTE = setOf("posizione", "parcheggio", "casa_qui")

        /** Il PC risponde all'indirizzo di sempre? (fuori dal filo principale) */
        fun pcRisponde(c: android.content.Context): Boolean = try {
            okhttp3.OkHttpClient.Builder().callTimeout(4, TimeUnit.SECONDS).build()
                .newCall(okhttp3.Request.Builder().url(Impostazioni.server(c) + "/api/versione").build()).execute().use { it.isSuccessful }
        } catch (e: Exception) {
            false
        }

        // l'app intera aperta adesso (per dire qualcosa alla sua pagina da fuori: «riattacca» arrivato dal PC)
        @Volatile private var attuale: java.lang.ref.WeakReference<Principale>? = null

        /** Un comando per la pagina dell'app intera, se è aperta e pronta. */
        fun allaPagina(codice: String) {
            val a = attuale?.get() ?: return
            a.runOnUiThread { if (a.paginaPronta && !a.isDestroyed) a.web.evaluateJavascript(codice, null) }
        }

        /** Un'azione chiesta dalla pagina (app intera o versione piccola): solo quelle permesse, le lente fuori dal filo principale. */
        fun daPagina(a: Activity, json: String): String {
            val d = try { JSONObject(json) } catch (e: Exception) { return JSONObject().put("ok", false).toString() }
            if (d.optString("azione") !in DALLA_PAGINA) {
                return JSONObject().put("ok", false).put("testo", "Questa la faccio solo con il tuo sì, dal PC o dal pulsante.").toString()
            }
            if (d.optString("azione") in LENTE) return Azioni.esegui(a, d).toString()
            var esito = JSONObject().put("ok", false).put("testo", "Il telefono non ha risposto.")
            val fatto = CountDownLatch(1)
            a.runOnUiThread {
                esito = Azioni.esegui(a, d)
                fatto.countDown()
            }
            fatto.await(10, TimeUnit.SECONDS)
            return esito.toString()
        }

        /** Telefono, SMS, WhatsApp, mappe, siti: si aprono con le app del telefono. */
        fun apriFuori(a: Activity, u: Uri) {
            try {
                val intent = if (u.scheme == "intent") Intent.parseUri(u.toString(), Intent.URI_INTENT_SCHEME)
                else Intent(Intent.ACTION_VIEW, u)
                intent.addCategory(Intent.CATEGORY_BROWSABLE)
                a.startActivity(intent)
            } catch (e: Exception) {
                Toast.makeText(a, "Non c'è un'app per aprirlo.", Toast.LENGTH_SHORT).show()
            }
        }

        /** Le impostazioni dove si sceglie l'app assistente (la scelta la fa l'utente, con un tocco). */
        fun apriSceltaAssistente(a: Activity) {
            for (azione in listOf(Settings.ACTION_VOICE_INPUT_SETTINGS, Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS, Settings.ACTION_SETTINGS)) {
                try {
                    a.startActivity(Intent(azione))
                    Toast.makeText(a, "Scegli «App assistente digitale» → Morgana", Toast.LENGTH_LONG).show()
                    return
                } catch (e: Exception) {
                    // su questo telefono la schermata si chiama diversamente: si prova la prossima
                }
            }
        }
    }

    private lateinit var web: WebView
    private val chiave = UUID.randomUUID().toString()
    @Volatile private var hostAttuale = ""
    private var richiestaMedia: PermissionRequest? = null
    private var sceltaFile: ValueCallback<Array<Uri>>? = null
    private var riapriPermessi = false
    // l'assistente: il riconoscimento vocale e i messaggi per la pagina (in attesa finché non è caricata)
    private var ascolto: Ascolto? = null
    private var paginaPronta = false
    private val perLaPagina = mutableListOf<String>()
    private var ultimoAvvio = 0L
    private var sbloccoChiesto = false
    private var ultimiMargini = ""
    // eri dentro l'app (non in sottofondo)? Cambia solo quando l'app si vede del tutto o sparisce del tutto
    private var eraInPrimoPiano = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // il tasto Home tenuto premuto arriva ancora qui se l'assistente è stato scelto prima della versione piccola:
        // la si apre e l'app intera non compare
        if (daAscoltare(intent)) {
            inoltra(intent)
            finish()
            return
        }
        Servizio.canali(this)
        attuale = java.lang.ref.WeakReference(this)
        web = WebView(this)
        val radice = android.widget.FrameLayout(this)
        radice.addView(web, android.widget.FrameLayout.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT,
            android.view.ViewGroup.LayoutParams.MATCH_PARENT))
        setContentView(radice)
        Margini.segui(this, radice, web) { codice ->
            ultimiMargini = codice
            if (paginaPronta) web.evaluateJavascript(codice, null)
        }
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = true
            userAgentString = "$userAgentString MorganaApp/${BuildConfig.VERSION_NAME}"
        }
        CookieManager.getInstance().setAcceptCookie(true)
        web.addJavascriptInterface(Ponte(), "MorganaApp")
        web.webViewClient = Navigazione()
        // «Scarica l'app» (un aggiornamento): lo scarica Chrome, poi si installa sopra senza perdere niente
        web.setDownloadListener { url, _, _, _, _ -> apriFuori(this, Uri.parse(url)) }
        web.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread { permessoMedia(request) }
            }

            // gli errori della pagina dentro l'app finiscono nella «scatola nera» (poi al PC)
            override fun onConsoleMessage(m: android.webkit.ConsoleMessage): Boolean {
                if (m.messageLevel() == android.webkit.ConsoleMessage.MessageLevel.ERROR) {
                    MorganaApp.annota(this@Principale, "PAGINA ${m.message().take(300)} (${m.sourceId().substringAfterLast('/')}:${m.lineNumber()})")
                }
                return false
            }

            override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                sceltaFile?.onReceiveValue(null)
                sceltaFile = cb
                return try {
                    startActivityForResult(params.createIntent(), SCEGLI_FILE)
                    true
                } catch (e: ActivityNotFoundException) {
                    sceltaFile = null
                    false
                }
            }
        }
        Promemoria.programma(this) // le sveglie dei promemoria (anche dopo un aggiornamento)
        when {
            codiceQr(intent) != null -> { Impostazioni.impostaModo(this, "pc"); carica(intent) } // il QR del PC: collegata
            Impostazioni.modo(this) == null -> sceltaIniziale() // la prima volta (un amico a cui l'hai passata)
            !Impostazioni.solo(this) && Impostazioni.server(this).isBlank() -> chiediServer()
            else -> carica(intent)
        }
        gestisci(intent)
        Thread { Aggiornamento.chiediVersione(this) }.start() // c'è una versione nuova sul PC? si aggiorna da sola
    }

    /** La prima volta: da sola sul telefono (con le chiavi gratuite) o collegata a una Morgana sul PC? */
    private fun sceltaIniziale() {
        AlertDialog.Builder(this)
            .setTitle("Benvenuto in Morgana")
            .setMessage("Come vuoi usarla?\n\n📱 Sul telefono: è tutta tua e funziona da sola, gratis. Ti spiega come avere " +
                "le chiavi gratuite (un minuto, senza carta di credito).\n\n🖥️ Collegata a un PC: se hai già Morgana sul " +
                "computer, la colleghi con il codice di 6 cifre che compare lì.")
            .setCancelable(false)
            .setPositiveButton("📱 Sul telefono") { _, _ -> cambiaModo("solo") }
            .setNegativeButton("🖥️ Collegata a un PC") { _, _ -> cambiaModo("pc") }
            .show()
    }

    private fun cambiaModo(modo: String) {
        Impostazioni.impostaModo(this, modo)
        if (modo == "pc" && Impostazioni.server(this).isBlank()) chiediServer() else carica(null)
    }

    /** La pagina aperta adesso è quella giusta (del PC, o quella dentro l'app per l'uso da sola)? */
    private fun hostBuono(host: String) = host == Impostazioni.host(this) ||
        (host == PagineLocali.HOST && (Impostazioni.solo(this) || Impostazioni.ponte(this) != null || paginaDiRiserva))

    // Morgana come Home e il PC che non risponde: la pagina dentro l'app (la Plancia funziona anche così, con i tasti)
    private var paginaDiRiserva = false

    /** Aperta dal tasto Home (Morgana è la Home): si mostra la Plancia. */
    private fun daCasa(i: Intent?) = i?.action == Intent.ACTION_MAIN && i.hasCategory(Intent.CATEGORY_HOME)

    /** Aperta da Morgana stessa (notifica, widget, tasto rapido)? Solo allora contano «percorso» e «ascolta». */
    private fun nostro(i: Intent?) = i?.getStringExtra("firma") == Impostazioni.firma(this)

    /** Il QR del PC (https://…/collega?codice=123456): si apre l'app e si collega da sola con quel codice. */
    private fun codiceQr(i: Intent?): String? {
        val u = i?.data ?: return null
        if (i.action != Intent.ACTION_VIEW || u.host != Impostazioni.host(this) || u.path != "/collega") return null
        return u.getQueryParameter("codice")?.filter { it.isDigit() }?.takeIf { it.length == 6 }
    }

    private fun carica(i: Intent?) {
        paginaDiRiserva = false
        if (Impostazioni.solo(this)) {
            web.loadUrl(PagineLocali.INDIRIZZO)
            return
        }
        val qr = codiceQr(i)
        val percorso = when {
            qr != null -> "/installa?codice=$qr"
            nostro(i) -> i?.getStringExtra("percorso")?.takeIf { it.startsWith("/") && !it.startsWith("//") } ?: "/telefono"
            else -> "/telefono"
        }
        // collegata senza Tailscale: la pagina dentro l'app, che parla con il PC dal ponte (con i dettagli della notifica)
        if (qr == null && Impostazioni.usaPonte(this)) {
            val dettagli = percorso.substringAfter('?', "")
            web.loadUrl(PagineLocali.INDIRIZZO_PC + if (dettagli.isNotEmpty()) "&$dettagli" else "")
            return
        }
        val pagina = Impostazioni.server(this) + percorso
        if (qr == null && Impostazioni.daConsegnare(this)) {
            dopoConsegna = pagina
            web.loadUrl(PagineLocali.CONSEGNA)
            web.postDelayed({ consegnaFinita() }, 3_000) // se non rispondesse si va avanti lo stesso
        } else apriDalPc(pagina)
    }

    // --- Prima la pagina del PC (sempre aggiornata, e la sua copia si apre anche a PC spento). Quella dentro l'app solo se
    // il PC non risponde e la copia non c'è ancora ---------------------------------------------------------------------
    @Volatile private var dopoConsegna: String? = null
    @Volatile private var pulisciStoria = false
    private var arrivata = false
    private var dentroPerRiserva = false
    private val seMuto = Runnable { if (!arrivata) apriDentro() }

    private fun apriDalPc(pagina: String) {
        arrivata = false
        dentroPerRiserva = false
        web.removeCallbacks(seMuto)
        web.loadUrl(pagina)
        if (Impostazioni.ponte(this) != null) web.postDelayed(seMuto, 9_000) // un PC spento non dice di no: non risponde e basta
    }

    private fun apriDentro() {
        web.removeCallbacks(seMuto)
        dentroPerRiserva = true
        Impostazioni.segnaConsegnata(this, false) // quello che le dici qui va poi portato di là
        pulisciStoria = true
        MorganaApp.annota(this, "PC senza risposta: uso la pagina dentro l'app")
        web.loadUrl(PagineLocali.INDIRIZZO_PC)
    }

    private fun consegnaFinita() {
        val pagina = dopoConsegna ?: return
        dopoConsegna = null
        pulisciStoria = true
        apriDalPc(pagina)
    }

    /** Dalla pagina di dentro si torna a quella del PC appena risponde (e mai due volte in un minuto). */
    private var ultimoRitorno = 0L
    private fun tornaDalPc() {
        val adesso = android.os.SystemClock.elapsedRealtime()
        if (Impostazioni.server(this).isBlank() || (ultimoRitorno > 0 && adesso - ultimoRitorno < 60_000)) return
        ultimoRitorno = adesso
        Thread {
            if (!pcRisponde(this)) return@Thread
            Impostazioni.segnaPonteVivo(this, false)
            Impostazioni.ponteSaltato = true
            MorganaApp.annota(this, "Il PC risponde all'indirizzo di sempre: uso quello")
            runOnUiThread { if (!isFinishing && !isDestroyed && Uri.parse(web.url ?: "").host == PagineLocali.HOST) carica(null) }
        }.start()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (daAscoltare(intent)) {
            val adesso = System.currentTimeMillis()
            if (adesso - ultimoAvvio < 2_500) return // il sistema e il doppio tocco insieme: una volta sola
            ultimoAvvio = adesso
            if (eraInPrimoPiano) sbloccaPoi { ascolta() } // sei già nell'app: ti ascolta qui
            else {
                inoltra(intent) // dall'esterno: la versione piccola, sopra l'app che stavi usando
                moveTaskToBack(true)
            }
            return
        }
        if (codiceQr(intent) != null) Impostazioni.impostaModo(this, "pc") // il QR di un PC: si collega a quello
        if (codiceQr(intent) != null || (nostro(intent) && intent.getStringExtra("percorso") != null)) carica(intent)
        gestisci(intent)
    }

    /** Aperta come assistente (tasto Home tenuto premuto, gesto, cuffie) o da un tasto «parla» di Morgana. */
    private fun daAscoltare(i: Intent?) = i?.action == Intent.ACTION_ASSIST || i?.action == "android.intent.action.VOICE_COMMAND" ||
        (nostro(i) && i?.getBooleanExtra("ascolta", false) == true)

    /** La versione piccola, che ascolta subito. */
    private fun inoltra(i: Intent) {
        startActivity(Impostazioni.firmato(this, Intent(this, Piccola::class.java)
            .putExtra("ascolta", true).putExtra("inoltrata", i.action == Intent.ACTION_ASSIST)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)))
    }

    /** Le scorciatoie dell'icona, e l'app intera aperta dalla versione piccola (↗ o i permessi). */
    private fun gestisci(i: Intent?) {
        if (i?.action == Intent.ACTION_SEND) {  // «Condividi → Morgana» da un'altra app
            setIntent(Intent(this, Principale::class.java))
            val testo = i.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()?.take(8000).orEmpty()
            val titolo = i.getStringExtra(Intent.EXTRA_SUBJECT)?.take(200).orEmpty()
            val foto: android.net.Uri? = if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_STREAM, android.net.Uri::class.java)
            else @Suppress("DEPRECATION") i.getParcelableExtra(Intent.EXTRA_STREAM)
            Thread {
                val immagine = foto?.let { Condivisione.fotoPiccola(this, it) }.orEmpty()
                if (testo.isBlank() && immagine.isBlank()) return@Thread
                val json = JSONObject().put("testo", testo).put("titolo", titolo).put("immagine", immagine)
                runOnUiThread { perPagina("window.morganaDaApp&&morganaDaApp.condiviso&&morganaDaApp.condiviso(${JSONObject.quote(json.toString())})") }
            }.start()
        }
        if (i != null && nostro(i) && i.getBooleanExtra("riprendi", false)) {
            i.removeExtra("riprendi")
            perPagina("window.morganaDaApp&&morganaDaApp.riprendi&&morganaDaApp.riprendi()")
        }
        if (i != null && nostro(i) && i.getBooleanExtra("permessi", false)) {
            i.removeExtra("permessi")
            mostraPermessi()
        }
        if (i != null && nostro(i) && i.getBooleanExtra("aggiorna_app", false)) { // la notifica «C'è la versione…»
            i.removeExtra("aggiorna_app")
            Aggiornamento.aggiornaAmici(this)
        }
        if (i != null && nostro(i) && i.getBooleanExtra("suoneria", false)) { // dal menu della versione piccola
            i.removeExtra("suoneria")
            Suonerie.scegli(this)
        }
        // la Plancia: dal tasto Home (se Morgana è la Home), dal guardiano o dalla sua notifica
        if (daCasa(i)) perPagina("window.morganaDaApp&&morganaDaApp.casa&&morganaDaApp.casa()")
        if (i != null && nostro(i) && (i.getBooleanExtra("plancia", false) || i.getStringExtra("blocco") != null)) {
            val blocco = i.getStringExtra("blocco")
            i.removeExtra("plancia")
            i.removeExtra("blocco")
            perPagina(if (blocco != null) "window.morganaDaApp&&morganaDaApp.blocco&&morganaDaApp.blocco(${JSONObject.quote(blocco)})"
            else "window.morganaDaApp&&morganaDaApp.casa&&morganaDaApp.casa()")
        }
        // le scorciatoie dell'icona (tieni premuta l'icona di Morgana): il parcheggio
        if (i?.action == "it.morgana.app.PARCHEGGIA" || i?.action == "it.morgana.app.MACCHINA") {
            val stato = if (i.action == "it.morgana.app.PARCHEGGIA") "salva" else "dove"
            setIntent(Intent(this, Principale::class.java))
            sbloccaPoi {
                Thread {
                    val r = Azioni.esegui(this, JSONObject().put("azione", "parcheggio").put("stato", stato))
                    runOnUiThread { Toast.makeText(this, r.optString("testo"), Toast.LENGTH_LONG).show() }
                }.start()
            }
            return
        }
    }

    /** A telefono bloccato Morgana non si usa: prima l'impronta o il PIN (come Gemini per le cose personali). */
    private fun sbloccaPoi(dopo: () -> Unit) {
        val km = getSystemService(KeyguardManager::class.java)
        if (!km.isKeyguardLocked) {
            dopo()
            return
        }
        sbloccoChiesto = true
        km.requestDismissKeyguard(this, object : KeyguardManager.KeyguardDismissCallback() {
            override fun onDismissSucceeded() {
                sbloccoChiesto = false
                dopo()
            }

            override fun onDismissCancelled() {
                sbloccoChiesto = false
                moveTaskToBack(true)
            }

            override fun onDismissError() {
                sbloccoChiesto = false
                moveTaskToBack(true)
            }
        })
    }

    private fun perPagina(codice: String, sePronta: Boolean = false) {
        if (paginaPronta) web.evaluateJavascript(codice, null)
        else if (!sePronta) perLaPagina += codice
    }

    fun ascolta() {
        if (!ha(Manifest.permission.RECORD_AUDIO)) {
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), PERMESSO_ASCOLTO)
            return
        }
        val a = ascolto ?: Ascolto(this,
            stato = { s -> perPagina("window.morganaDaApp&&morganaDaApp.stato(${JSONObject.quote(s)})") },
            parziale = { t -> perPagina("window.morganaDaApp&&morganaDaApp.parziale(${JSONObject.quote(t)})", sePronta = true) },
            finale = { t -> perPagina("window.morganaDaApp&&morganaDaApp.detto(${JSONObject.quote(t)})") },
            livello = { db -> perPagina("window.morganaDaApp&&morganaDaApp.livello&&morganaDaApp.livello(${"%.1f".format(java.util.Locale.ROOT, db)})", sePronta = true) },
        ).also { ascolto = it }
        if (!a.disponibile()) {
            Toast.makeText(this, "Manca il riconoscimento vocale di Google: usa il 🎙️ nella pagina.", Toast.LENGTH_LONG).show()
            return
        }
        (getSystemService(VIBRATOR_SERVICE) as android.os.Vibrator)
            .vibrate(android.os.VibrationEffect.createOneShot(35, android.os.VibrationEffect.DEFAULT_AMPLITUDE))
        a.avvia()
    }

    override fun onResume() {
        super.onResume()
        visibile = true
        eraInPrimoPiano = true
        attuale = java.lang.ref.WeakReference(this)
        web.onResume()
        Azioni.smettiDiSuonare(this) // «trova il telefono»: trovato
        // la chiamata di Morgana arrivata ad app chiusa: adesso la mostra (e la fa squillare) la pagina
        (getSystemService(NOTIFICATION_SERVICE) as android.app.NotificationManager).cancel(Servizio.ID_CHIAMATA)
        // aperta sopra la schermata di blocco (chiamata di Morgana, doppio tocco): prima si sblocca
        if (!sbloccoChiesto && getSystemService(KeyguardManager::class.java).isKeyguardLocked) sbloccaPoi { }
        if (riapriPermessi) {
            riapriPermessi = false
            mostraPermessi()
        }
        // la versione per gli amici: c'è una versione nuova pubblicata? (al massimo ogni 6 ore)
        Aggiornamento.controllaAmici(this, { n -> runOnUiThread { chiediAggiornamento(n) } })
        if (dentroPerRiserva) tornaDalPc()
        // tornata dalle impostazioni (accesso all'utilizzo, Home): la Plancia si rinfresca e il guardiano parte se serve
        Guardiano.aggiorna(this)
        perPagina("window.plancia&&plancia.ritorno&&plancia.ritorno()", sePronta = true)
    }

    /** La versione per gli amici ha trovato un aggiornamento: la prima volta chiede anche se d'ora in poi farlo da sola. */
    private fun chiediAggiornamento(n: Aggiornamento.Nuova) {
        if (isFinishing || !visibile) return
        val novita = if (n.note.isNotBlank()) "\n\nNovità: ${n.note}" else ""
        val b = AlertDialog.Builder(this).setTitle("🔄 C'è la versione 1.${n.versione} di Morgana")
        if (Impostazioni.consensoAggiornamenti(this).isEmpty()) {
            b.setMessage("Vuoi che d'ora in poi Morgana si aggiorni da sola quando esce una versione nuova?$novita\n\n" +
                    "Puoi cambiarlo quando vuoi dal menu ☰ → ⚙️ Impostazioni → Aggiornamenti automatici.")
                .setPositiveButton("⚡ Sì, da sola") { _, _ ->
                    Impostazioni.impostaConsensoAggiornamenti(this, true)
                    Aggiornamento.aggiornaAmici(this)
                }
                .setNeutralButton("Aggiorna solo ora") { _, _ ->
                    Impostazioni.impostaConsensoAggiornamenti(this, false)
                    Aggiornamento.aggiornaAmici(this)
                }
                .setNegativeButton("Più tardi") { _, _ -> Impostazioni.impostaConsensoAggiornamenti(this, false) }
        } else {
            b.setMessage("Vuoi aggiornarla adesso?$novita")
                .setPositiveButton("⬇️ Aggiorna") { _, _ -> Aggiornamento.aggiornaAmici(this) }
                .setNegativeButton("Più tardi", null)
        }
        b.show()
    }

    /** ☰ → 🔄 Aggiorna Morgana: controlla adesso; come va lo racconta alla pagina, che è aperta lì. */
    private fun aggiornaOra() {
        val racconta = { fase: String, versione: Int, testo: String ->
            val dati = JSONObject().put("fase", fase).put("versione", versione).put("testo", testo)
            runOnUiThread { perPagina("window.morganaDaApp&&morganaDaApp.aggiornamento&&morganaDaApp.aggiornamento($dati)", sePronta = true) }
        }
        if (BuildConfig.AMICI) Aggiornamento.controllaAmici(this, { n ->
            racconta("testo", n.versione, "C'è la versione 1.${n.versione}: dimmi se la installo.")
            runOnUiThread { chiediAggiornamento(n) }
        }, forza = true, esito = { t -> racconta("testo", 0, t) })
        else Aggiornamento.adesso(this) { fase, versione, testo -> racconta(fase, versione, testo) }
    }

    /** ☰ → ⚙️ Aggiornamenti automatici (versione per gli amici): da sola sì/no e «Controlla adesso». */
    private fun menuAggiornamenti() {
        val daSola = Impostazioni.consensoAggiornamenti(this) == "si"
        val mostra = { testo: String -> runOnUiThread { Toast.makeText(this, testo, Toast.LENGTH_LONG).show() } }
        AlertDialog.Builder(this)
            .setTitle("🔄 Aggiornamenti")
            .setMessage("Hai la versione ${BuildConfig.VERSION_NAME}.\n\n" + (if (daSola)
                "Quando esce una versione nuova Morgana si aggiorna da sola." else
                "Quando esce una versione nuova Morgana ti chiede prima di aggiornarsi."))
            .setPositiveButton("🔎 Controlla adesso") { _, _ ->
                Aggiornamento.controllaAmici(this, { n -> runOnUiThread { chiediAggiornamento(n) } }, forza = true, esito = mostra)
            }
            .setNeutralButton(if (daSola) "✋ Chiedimelo prima" else "⚡ Da sola") { _, _ ->
                Impostazioni.impostaConsensoAggiornamenti(this, !daSola)
                mostra(if (daSola) "Va bene: prima di aggiornarmi te lo chiedo." else "Va bene: mi aggiorno da sola.")
            }
            .setNegativeButton("Chiudi", null)
            .show()
    }

    override fun onPause() {
        visibile = false
        ascolto?.ferma()
        web.onPause()
        CookieManager.getInstance().flush()
        super.onPause()
    }

    override fun onStop() {
        eraInPrimoPiano = false
        // in sottofondo: «Dal vivo» si ferma (non deve ascoltare né parlare a schermo spento o in un'altra app)
        perPagina("window.morganaDaApp&&morganaDaApp.nascosta&&morganaDaApp.nascosta()", sePronta = true)
        super.onStop()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        when {
            web.canGoBack() -> web.goBack()
            // Morgana è la Home: «indietro» chiude quello che c'è sopra e torna alla Plancia (dalla Home non si esce)
            Plancia.eCasa(this) -> perPagina("window.morganaDaApp&&morganaDaApp.indietro&&morganaDaApp.indietro()", sePronta = true)
            else -> moveTaskToBack(true)
        }
    }

    private inner class Navigazione : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val u = request.url
            if ((u.scheme == "https" || u.scheme == "http") && hostBuono(u.host ?: "")) return false
            if (u.scheme == "morgana") {
                when (u.host) {
                    "indirizzo" -> chiediServer()
                    "solo" -> cambiaModo("solo")
                    else -> carica(null)
                }
                return true
            }
            apriFuori(this@Principale, u) // telefono, SMS, WhatsApp, mappe, siti: con le app del telefono
            return true
        }

        // da sola, o collegata senza Tailscale: la pagina la dà l'app stessa (solo per il suo indirizzo finto)
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): android.webkit.WebResourceResponse? =
            PagineLocali.risposta(this@Principale, request.url)

        override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
            hostAttuale = Uri.parse(url).host ?: ""
            paginaPronta = false
            view.keepScreenOn = false
        }

        override fun onPageCommitVisible(view: WebView, url: String) {
            if (url.startsWith(PagineLocali.CONSEGNA)) return
            arrivata = true
            view.removeCallbacks(seMuto)
        }

        /** Il telefono ha chiuso la pagina (di solito per la memoria finita, con un 3D pesante): si riapre, invece di chiudere l'app. */
        override fun onRenderProcessGone(view: WebView, detail: android.webkit.RenderProcessGoneDetail): Boolean {
            MorganaApp.annota(this@Principale, "PAGINA chiusa dal telefono (${if (detail.didCrash()) "errore" else "memoria finita"})")
            paginaPronta = false
            view.removeCallbacks(seMuto)
            (view.parent as? android.view.ViewGroup)?.removeView(view)
            view.destroy()
            if (!isFinishing && !isDestroyed) {
                Toast.makeText(this@Principale, "Il telefono aveva finito la memoria: riapro Morgana.", Toast.LENGTH_LONG).show()
                recreate()
            }
            return true
        }

        override fun onPageFinished(view: WebView, url: String) {
            if (url.startsWith(PagineLocali.CONSEGNA)) return
            hostAttuale = Uri.parse(url).host ?: ""
            if (pulisciStoria) { // «indietro» non deve riportare alla pagina di passaggio
                pulisciStoria = false
                view.clearHistory()
            }
            if (hostBuono(hostAttuale)) {
                view.evaluateJavascript("window.__morganaChiave='$chiave';window.dispatchEvent(new Event('morgana-app'));", null)
                if (ultimiMargini.isNotEmpty()) view.evaluateJavascript(ultimiMargini, null)
                paginaPronta = true
                perLaPagina.forEach { view.evaluateJavascript(it, null) }  // quello che hai detto mentre si caricava
                perLaPagina.clear()
            }
            CookieManager.getInstance().flush()
            val collegataAlPc = Impostazioni.biscotto(this@Principale) != null || Impostazioni.ponte(this@Principale) != null
            if (collegataAlPc || Impostazioni.solo(this@Principale)) {
                if (collegataAlPc) Servizio.avvia(this@Principale)
                if (!Impostazioni.permessiMostrati(this@Principale)) {
                    Impostazioni.segnaPermessiMostrati(this@Principale)
                    mostraPermessi()
                }
            }
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (!request.isForMainFrame) return
            // Morgana è la Home: mai una pagina d'errore al posto della Home. La pagina dentro l'app, con la Plancia
            if (Plancia.eCasa(this@Principale) && !paginaDiRiserva) {
                paginaDiRiserva = true
                view.loadUrl("https://${PagineLocali.HOST}/telefono?solo=1&casa=1")
                return
            }
            if (Impostazioni.ponte(this@Principale) != null && request.url.host != PagineLocali.HOST) { // si usa la pagina di dentro
                apriDentro()
                return
            }
            view.loadDataWithBaseURL(null, """
                <body style="background:#0b0614;color:#e9e3ff;font-family:sans-serif;padding:32px;text-align:center">
                <h2 style="color:#a78bfa">Morgana</h2><p>Non raggiungo il PC.</p>
                <p style="color:#a99fc6">Controlla che il PC sia acceso e connesso a internet.</p>
                <p><a href="morgana://riprova" style="color:#fff;background:#6d28d9;padding:12px 22px;border-radius:12px;
                text-decoration:none;display:inline-block">Riprova</a></p>
                <p><a href="morgana://indirizzo" style="color:#a99fc6">L'indirizzo del PC è cambiato?</a></p>
                <p><a href="morgana://solo" style="color:#a99fc6">Non hai un PC con Morgana? Usala da sola sul telefono</a></p></body>""".trimIndent(),
                "text/html", "utf-8", null)
        }
    }

    private fun chiediServer() {
        val campo = EditText(this).apply { setText(Impostazioni.server(this@Principale).ifBlank { "https://" }); setSingleLine() }
        AlertDialog.Builder(this)
            .setTitle("Indirizzo di Morgana")
            .setMessage("Scrivi il link che vedi sul PC nel pannello 📲 Telefono (finisce con .ts.net).")
            .setView(campo)
            .setCancelable(false)
            .setPositiveButton("Collega") { _, _ ->
                Impostazioni.impostaServer(this, campo.text.toString())
                carica(null)
            }
            .show()
    }

    // --- Microfono e fotocamera per la pagina (parlare, foto, ologramma) ------------------------------------------
    private fun permessoMedia(r: PermissionRequest) {
        // la pagina del PC, oppure quella dentro l'app (l'indirizzo finto lo serve solo l'app: non può essere altro)
        if (!hostBuono(r.origin.host ?: "")) {
            r.deny()
            return
        }
        val servono = mutableListOf<String>()
        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE in r.resources && !ha(Manifest.permission.RECORD_AUDIO)) servono += Manifest.permission.RECORD_AUDIO
        if (PermissionRequest.RESOURCE_VIDEO_CAPTURE in r.resources && !ha(Manifest.permission.CAMERA)) servono += Manifest.permission.CAMERA
        if (servono.isEmpty()) r.grant(r.resources) else {
            richiestaMedia = r
            requestPermissions(servono.toTypedArray(), PERMESSI_MEDIA)
        }
    }

    private fun ha(p: String) = checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == PERMESSI_MEDIA) {
            richiestaMedia?.let { rq ->
                val concessi = rq.resources.filter {
                    (it == PermissionRequest.RESOURCE_AUDIO_CAPTURE && ha(Manifest.permission.RECORD_AUDIO)) ||
                        (it == PermissionRequest.RESOURCE_VIDEO_CAPTURE && ha(Manifest.permission.CAMERA))
                }.toTypedArray()
                if (concessi.isNotEmpty()) rq.grant(concessi) else rq.deny()
            }
            richiestaMedia = null
        } else if (requestCode == PERMESSI_ELENCO) {
            mostraPermessi()
        } else if (requestCode == PERMESSO_ASCOLTO && ha(Manifest.permission.RECORD_AUDIO)) {
            ascolta()
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == SCEGLI_FILE) {
            sceltaFile?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data))
            sceltaFile = null
        }
        if (requestCode == Suonerie.SCEGLI_DAL_TELEFONO && resultCode == RESULT_OK) Suonerie.sceltaDalTelefono(this, data)
        if (requestCode == 41) perPagina("window.plancia&&plancia.ritorno&&plancia.ritorno()", sePronta = true) // la scelta della Home
    }

    // --- ⚙️ Cosa può fare Morgana sul telefono: ogni permesso lo accende l'utente, con un tocco -----------------------
    private class Voce(val nome: String, val perche: String, val acceso: () -> Boolean, val alterna: Boolean = false,
                       val accendi: () -> Unit)

    /** Morgana è l'assistente del telefono (al posto di Gemini)? */
    private fun assistente(): Boolean = try {
        if (Build.VERSION.SDK_INT >= 29) getSystemService(RoleManager::class.java).isRoleHeld(RoleManager.ROLE_ASSISTANT)
        else Settings.Secure.getString(contentResolver, "assistant")?.contains(packageName) == true
    } catch (e: Exception) {
        false
    }

    private fun scegliAssistente() {
        riapriPermessi = true
        apriSceltaAssistente(this)
    }

    private fun chiedi(vararg p: String) = requestPermissions(arrayOf(*p), PERMESSI_ELENCO)

    private fun impostazione(azione: String, conPacchetto: Boolean) {
        riapriPermessi = true
        try {
            startActivity(if (conPacchetto) Intent(azione, Uri.parse("package:$packageName")) else Intent(azione))
        } catch (e: Exception) {
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
        }
    }

    /** Quelli che servono a tutti; gli altri, che accendono funzioni particolari, dietro «Altri permessi». */
    private var tuttiPermessi = false

    fun mostraPermessi() {
        val pm = getSystemService(POWER_SERVICE) as PowerManager
        val voci = mutableListOf(
            Voce("🤖 Al posto di Gemini", "tieni premuto il tasto Home (o di accensione): compare Morgana piccola, sopra l'app che stai usando",
                { assistente() }) { scegliAssistente() },
            Voce("⚡ Doppio tocco del tasto di accensione", "premilo due volte di fila e Morgana ti ascolta (tocca per accendere o spegnere)",
                { Impostazioni.doppioTasto(this) }, alterna = true) {
                Impostazioni.impostaDoppioTasto(this, !Impostazioni.doppioTasto(this))
                mostraPermessi()
            },
            Voce("🎙️ Microfono", "per parlarle", { ha(Manifest.permission.RECORD_AUDIO) }) { chiedi(Manifest.permission.RECORD_AUDIO) },
            Voce("🔔 Notifiche", "avvisi, promemoria e chiamate di Morgana",
                { Build.VERSION.SDK_INT < 33 || ha(Manifest.permission.POST_NOTIFICATIONS) }) {
                if (Build.VERSION.SDK_INT >= 33) chiedi(Manifest.permission.POST_NOTIFICATIONS)
            },
            Voce("📞 Chiamate a tutto schermo", "«chiamami alle 8»: a schermo spento la chiamata di Morgana compare come una telefonata",
                { Build.VERSION.SDK_INT < 34 || (getSystemService(NOTIFICATION_SERVICE) as android.app.NotificationManager).canUseFullScreenIntent() }) {
                if (Build.VERSION.SDK_INT >= 34) impostazione(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, true)
            },
            Voce("📵 Chiudere le telefonate", "«Morgana, riattacca» detto al PC, o il tasto Morgana nelle impostazioni rapide (durante una telefonata diventa «Riattacca»)",
                { Chiamate.permesso(this) }) { if (Build.VERSION.SDK_INT >= 28) chiedi(Manifest.permission.ANSWER_PHONE_CALLS) },
            Voce("🗣️ Insegna la mia voce al PC", if (Impostazioni.copiaVoceNonVa(this)) "su questo telefono non funziona (tocca per riprovare)"
                else "le frasi che mi dici qui aiutano il PC a riconoscerti meglio (tenute a parte da quelle del PC; tocca per accendere o spegnere)",
                { Impostazioni.voceAlPc(this) }, alterna = true) {
                Impostazioni.impostaVoceAlPc(this, !Impostazioni.voceAlPc(this))
                mostraPermessi()
            },
            Voce("📍 Posizione", "«dove sono?», il parcheggio, il meteo e i posti qui vicino",
                { ha(Manifest.permission.ACCESS_FINE_LOCATION) || ha(Manifest.permission.ACCESS_COARSE_LOCATION) }) {
                chiedi(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
            },
            Voce("🏠 Casa e luoghi", "sapere quando arrivi o esci di casa (posizione «sempre»)", {
                Build.VERSION.SDK_INT < 29 || ha(Manifest.permission.ACCESS_BACKGROUND_LOCATION)
            }) {
                if (!ha(Manifest.permission.ACCESS_FINE_LOCATION)) chiedi(Manifest.permission.ACCESS_FINE_LOCATION)
                else if (Build.VERSION.SDK_INT >= 29) {
                    Toast.makeText(this, "Scegli «Consenti sempre»", Toast.LENGTH_LONG).show()
                    chiedi(Manifest.permission.ACCESS_BACKGROUND_LOCATION)
                }
            },
            Voce("🚗 L'auto (Bluetooth)", "salendo in auto la modalità guida, scendendo il parcheggio segnato da solo",
                { Impostazioni.auto(this) && (Build.VERSION.SDK_INT < 31 || ha(Manifest.permission.BLUETOOTH_CONNECT)) }, alterna = true) {
                if (Build.VERSION.SDK_INT >= 31 && !ha(Manifest.permission.BLUETOOTH_CONNECT)) {
                    Impostazioni.impostaAuto(this, true)
                    chiedi(Manifest.permission.BLUETOOTH_CONNECT)
                } else {
                    Impostazioni.impostaAuto(this, !Impostazioni.auto(this))
                    mostraPermessi()
                }
            },
            Voce("🌙 Non disturbare", "«buonanotte» mette il telefono in silenzio (passano sveglie e preferiti)", {
                (getSystemService(NOTIFICATION_SERVICE) as android.app.NotificationManager).isNotificationPolicyAccessGranted
            }) { impostazione(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS, false) },
            Voce("📅 Calendario", "gli appuntamenti del telefono nel buongiorno e in «cosa ho domani?»",
                { ha(Manifest.permission.READ_CALENDAR) }) { chiedi(Manifest.permission.READ_CALENDAR) },
            Voce("👥 Contatti", "chiamare e scrivere per nome", { ha(Manifest.permission.READ_CONTACTS) }) { chiedi(Manifest.permission.READ_CONTACTS) },
            Voce("📞 Telefonate", "far partire una chiamata da sola", { ha(Manifest.permission.CALL_PHONE) }) { chiedi(Manifest.permission.CALL_PHONE) },
            Voce("✉️ SMS", "mandare un SMS da sola", { ha(Manifest.permission.SEND_SMS) }) { chiedi(Manifest.permission.SEND_SMS) },
            Voce("🪟 Aprire le app da sola", "anche quando Morgana è chiusa", { Settings.canDrawOverlays(this) }) {
                impostazione(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, true)
            },
            Voce("🔋 Sempre collegata", "senza che la batteria la addormenti", { pm.isIgnoringBatteryOptimizations(packageName) }) {
                @Suppress("BatteryLife")
                impostazione(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, true)
            },
            Voce("⬆️ Aggiornarsi da sola", "le versioni nuove si installano sopra, senza disinstallare", { packageManager.canRequestPackageInstalls() }) {
                impostazione(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, true)
            },
        )
        // la versione per gli amici non ha questi permessi (così Android la installa senza storie)
        if (BuildConfig.AMICI) voci.removeAll { v ->
            listOf("⚡", "🏠", "🚗", "📞 Telefonate", "✉️", "🪟", "⬆️", "🔋", "📵", "🗣️").any { v.nome.startsWith(it) }
        }
        if (Build.VERSION.SDK_INT < 28) voci.removeAll { it.nome.startsWith("📵") } // (Android 8: non si può)
        if (Build.VERSION.SDK_INT < 33 || Impostazioni.solo(this)) voci.removeAll { it.nome.startsWith("🗣️") }
        // prima quelli che servono a tutti: così si capisce da dove partire, e l'elenco sta in una schermata
        val importanti = listOf("🔔", "🎙️", "📞 Chiamate", "🔋", "🪟", "⬆️")
        fun posto(v: Voce) = importanti.indexOfFirst { v.nome.startsWith(it) }
        val prime = voci.filter { posto(it) >= 0 }.sortedBy { posto(it) }
        val altre = voci.filter { posto(it) < 0 }
        val elenco = if (tuttiPermessi) altre else prime
        val righe = elenco.map { v -> (if (v.acceso()) "✅  " else "⬜  ") + v.nome + "\n      " + v.perche }.toMutableList()
        righe += if (tuttiPermessi) "⬅️  Quelli importanti"
            else "➕  Altri permessi (${altre.count { it.acceso() }} accesi su ${altre.size})\n      posizione, contatti, calendario, auto… solo se usi quelle funzioni"
        AlertDialog.Builder(this)
            .setTitle(if (tuttiPermessi) "⚙️ Altri permessi" else "⚙️ Cosa può fare Morgana")
            .setItems(righe.toTypedArray()) { _, i ->
                if (i == elenco.size) {
                    tuttiPermessi = !tuttiPermessi
                    mostraPermessi()
                } else if (elenco[i].alterna || !elenco[i].acceso()) elenco[i].accendi()
            }
            .setPositiveButton("Fatto", null)
            .show()
    }

    // --- Il ponte con la pagina --------------------------------------------------------------------------------
    inner class Ponte {
        private fun buona(k: String) = k == chiave && hostBuono(hostAttuale)

        /** Un promemoria (o «chiamami alle…») messo dal cervello del telefono: lo suona la sveglia di Android. */
        @JavascriptInterface
        fun promemoria(k: String, json: String): Boolean = buona(k) && Promemoria.daPagina(this@Principale, json)

        @JavascriptInterface
        fun rispostoPromemoria(k: String, chiave: String) {
            if (buona(k)) Promemoria.risposto(this@Principale, chiave)
        }

        /** «Cancella il promemoria del…» detto al telefono: via dalla sveglia. Quanti ne ha tolti. */
        @JavascriptInterface
        fun togliPromemoria(k: String, testo: String): Int = if (buona(k)) Promemoria.togli(this@Principale, testo.take(200)) else 0

        /** La schermata «Morgana ti chiama» nella pagina: suona la suoneria scelta (di Morgana o del telefono). */
        @JavascriptInterface
        fun suona(k: String): Boolean = buona(k) && Suonerie.suona(this@Principale)

        @JavascriptInterface
        fun smetti(k: String) {
            if (buona(k)) Suonerie.smetti(this@Principale)
        }

        /** 🎵 La scelta della suoneria (dal menu ☰ della pagina). */
        @JavascriptInterface
        fun scegliSuoneria(k: String) {
            if (buona(k)) runOnUiThread { if (visibile) Suonerie.scegli(this@Principale) }
        }

        /** «solo» (da sola sul telefono) o «pc» (collegata a un PC con Morgana). */
        @JavascriptInterface
        fun modo(): String = Impostazioni.modo(this@Principale) ?: ""

        @JavascriptInterface
        fun cambiaModo(k: String, modo: String) {
            if (buona(k) && modo in setOf("solo", "pc")) runOnUiThread { this@Principale.cambiaModo(modo) }
        }

        /** «Chiama Mamma»: la finestra «Chiamo Mamma?» del telefono; la chiamata parte solo con il tuo tocco. */
        @JavascriptInterface
        fun chiamaNumero(k: String, numero: String, nome: String) {
            if (buona(k)) runOnUiThread { if (visibile) Azioni.confermaChiamata(this@Principale, numero, nome) }
        }

        /** 📤 Passa l'app a un amico (il file dell'app, con WhatsApp, Bluetooth…). */
        @JavascriptInterface
        fun condividi(k: String) {
            if (buona(k)) runOnUiThread { Condividi.apri(this@Principale) }
        }

        @JavascriptInterface
        fun esegui(k: String, json: String): String =
            if (!buona(k)) JSONObject().put("ok", false).put("testo", "non autorizzato").toString()
            else daPagina(this@Principale, json)

        @JavascriptInterface
        fun permessi(k: String) {
            if (buona(k)) runOnUiThread {
                tuttiPermessi = false
                mostraPermessi()
            }
        }

        /** Il 🎙️ della pagina nell'app: ascolta con il riconoscimento vocale del telefono. */
        @JavascriptInterface
        fun ascolta(k: String) {
            if (buona(k)) runOnUiThread { if (visibile) ascolta() }
        }

        /** «Dal vivo» in pausa, o il 🎙️ toccato di nuovo: smette di ascoltare. */
        @JavascriptInterface
        fun fermaAscolto(k: String) {
            if (buona(k)) runOnUiThread { ascolto?.ferma() }
        }

        @JavascriptInterface
        fun assistente(k: String) {
            if (buona(k)) runOnUiThread { scegliAssistente() }
        }

        @JavascriptInterface
        fun versione(): String = BuildConfig.VERSION_NAME

        @JavascriptInterface
        fun collegataAlPc(): Boolean = Servizio.connesso

        // --- Il collegamento senza Tailscale ---------------------------------------------------------------------
        /** Le chiavi del ponte (le tiene l'app, non la pagina): solo alla pagina dell'app collegata al PC. */
        @JavascriptInterface
        fun ponte(k: String): String = if (buona(k) && hostAttuale == PagineLocali.HOST) Impostazioni.ponte(this@Principale) ?: "" else ""

        /** La pagina del PC ha avuto dal PC le chiavi del ponte: da qui in poi l'app usa la pagina che ha dentro di sé. */
        @JavascriptInterface
        fun salvaPonte(k: String, json: String) {
            if (!buona(k) || hostAttuale != Impostazioni.host(this@Principale)) return
            if (!Impostazioni.impostaPonte(this@Principale, json)) return
            MorganaApp.annota(this@Principale, "PONTE pronto: d'ora in poi la pagina è dentro l'app")
            Impostazioni.ponteSaltato = false
            Impostazioni.segnaPonteVivo(this@Principale, true) // la pagina l'ha appena provato; se poi non va, lo dice ponteStato
            Impostazioni.segnaConsegnata(this@Principale, false)
            runOnUiThread { web.loadUrl(PagineLocali.INDIRIZZO_PC) }
            Servizio.avvia(this@Principale)
        }

        /** Le cose salvate dalla pagina di prima, da passare a quella nuova (una volta). */
        @JavascriptInterface
        fun trasloca(k: String, json: String) {
            if (buona(k) && hostAttuale == Impostazioni.host(this@Principale)) Impostazioni.conservaTrasloco(this@Principale, json)
        }

        /** (senza chiave: la pagina le chiede prima che l'app gliela dia; solo la pagina dell'app collegata al PC) */
        @JavascriptInterface
        fun trasloco(): String = if (hostAttuale == PagineLocali.HOST && Impostazioni.ponte(this@Principale) != null)
            Impostazioni.prendiTrasloco(this@Principale) ?: "" else ""

        /** Come va il ponte. Se non trova il PC ma all'indirizzo di prima (Tailscale) il PC risponde, si usa quello. */
        @JavascriptInterface
        fun ponteStato(k: String, stato: String) {
            if (!buona(k) || hostAttuale != PagineLocali.HOST) return
            if (stato == "diretto" || stato == "riserva") Impostazioni.segnaPonteVivo(this@Principale, true)
            else if (stato == "spento") runOnUiThread { tornaDalPc() }
        }

        /** La pagina dentro l'app passa quello che si era tenuta (vedi PagineLocali.CONSEGNA; vale solo mentre la si aspetta). */
        @JavascriptInterface
        fun consegna(json: String): Boolean {
            if (dopoConsegna == null) return false
            val presa = Impostazioni.conservaConsegna(this@Principale, json)
            runOnUiThread { consegnaFinita() }
            return presa
        }

        /** …e la pagina del PC lo riceve, una volta. */
        @JavascriptInterface
        fun consegnate(k: String): String = if (buona(k) && hostAttuale == Impostazioni.host(this@Principale)) Impostazioni.prendiConsegna(this@Principale) ?: "" else ""

        /** Con la fotocamera accesa si comanda senza toccare: lo schermo non si deve spegnere. */
        @JavascriptInterface
        fun schermoAcceso(k: String, si: Boolean) {
            if (buona(k)) runOnUiThread { web.keepScreenOn = si }
        }

        /** Un'immagine o un video nella Galleria: dice dove, o vuoto se non si può. */
        @JavascriptInterface
        fun salvaFile(k: String, nome: String, tipo: String, base64: String): String =
            if (buona(k)) Salvataggi.nellaGalleria(this@Principale, nome, tipo, base64) else ""

        /** Un aggiornamento dell'app arrivato dal ponte (senza Tailscale il servizio non lo può scaricare da sé). */
        @JavascriptInterface
        fun installaAggiornamento(k: String, base64: String) {
            if (buona(k) && hostAttuale == PagineLocali.HOST) Aggiornamento.daPagina(this@Principale, base64)
        }

        @JavascriptInterface
        fun versioneNumero(): Int = BuildConfig.VERSION_CODE

        /** ☰ → 🔄 Aggiorna Morgana → «Aggiorna adesso». */
        @JavascriptInterface
        fun aggiornaOra(k: String) {
            if (buona(k)) runOnUiThread { if (visibile) this@Principale.aggiornaOra() }
        }

        /** ☰ → 🔄 Aggiornamenti: c'è solo nella versione per gli amici che sa dove trovarli (il progetto GitHub). */
        @JavascriptInterface
        fun aggiornamentiDisponibili(): Boolean = BuildConfig.AMICI && Aggiornamento.github().isNotBlank()

        @JavascriptInterface
        fun aggiornamenti(k: String) {
            if (buona(k)) runOnUiThread { if (visibile) menuAggiornamenti() }
        }

        /** Le parole che contano per l'utente (la pagina le ricava dalla memoria): aiutano il riconoscimento. */
        @JavascriptInterface
        fun vocabolario(k: String, json: String) {
            if (buona(k)) Impostazioni.impostaVocabolario(this@Principale, json)
        }

        /** Cuffie collegate (con il filo o Bluetooth)? Allora nella modalità voce la si interrompe parlandole sopra. */
        @JavascriptInterface
        fun cuffie(k: String): Boolean = buona(k) && Cuffie.collegate(this@Principale)

        // --- La Plancia -----------------------------------------------------------------------------------------------
        /** I dati della Plancia (compiti, abitudini, piano, soldi, regola del mattino, guardiano): restano sul telefono. */
        @JavascriptInterface
        fun planciaDati(k: String): String = if (buona(k)) Plancia.dati(this@Principale) else ""

        @JavascriptInterface
        fun planciaSalva(k: String, json: String): Boolean = buona(k) && Plancia.salva(this@Principale, json)

        /** Le app installate (nome e pacchetto), per la ricerca della Plancia. */
        @JavascriptInterface
        fun appInstallate(k: String): String = if (buona(k)) Plancia.app(this@Principale) else "[]"

        @JavascriptInterface
        fun iconaApp(k: String, pkg: String): String = if (buona(k)) Plancia.icona(this@Principale, pkg.take(200)) else ""

        /** Apre un'app scelta nella Plancia. → "" se si è aperta, se no il perché (la regola del mattino). */
        @JavascriptInterface
        fun apriPacchetto(k: String, pkg: String): String {
            if (!buona(k)) return "non autorizzato"
            var esito = "Il telefono non ha risposto."
            val fatto = CountDownLatch(1)
            runOnUiThread {
                esito = Plancia.apri(this@Principale, pkg.take(200))
                fatto.countDown()
            }
            fatto.await(5, TimeUnit.SECONDS)
            return esito
        }

        /** Il tempo sullo schermo di oggi, per app (serve «accesso all'utilizzo»). */
        @JavascriptInterface
        fun tempoSchermo(k: String): String = if (buona(k)) Plancia.tempo(this@Principale).toString() else "{}"

        /** La prossima sveglia del telefono, Morgana come Home sì/no, i permessi che servono alla Plancia. */
        @JavascriptInterface
        fun statoPlancia(k: String): String = if (buona(k)) Plancia.stato(this@Principale).toString() else "{}"

        @JavascriptInterface
        fun permessoUso(k: String) {
            if (buona(k)) runOnUiThread { Plancia.chiediPermessoUso(this@Principale) }
        }

        @JavascriptInterface
        fun permessoSopra(k: String) {
            if (buona(k)) runOnUiThread {
                try {
                    startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
                } catch (e: Exception) {
                    // questo telefono non ha la schermata
                }
            }
        }

        @JavascriptInterface
        fun scegliCasa(k: String, si: Boolean) {
            if (buona(k)) runOnUiThread { Plancia.scegliCasa(this@Principale, si) }
        }
    }
}
