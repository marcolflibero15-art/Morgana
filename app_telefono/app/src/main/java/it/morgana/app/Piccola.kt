package it.morgana.app

import android.Manifest
import android.app.Activity
import android.app.KeyguardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.ConsoleMessage
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.util.UUID

/**
 * Morgana «piccola»: tieni premuto il tasto Home (o due tocchi del tasto di accensione, o il tasto rapido) e compare
 * una scheda in basso, sopra l'app che stai usando. Ascolta, risponde a voce e torna ad ascoltare finché parli; tocchi
 * fuori, dici «basta» o la lasci lì in silenzio e sparisce, e sotto c'è ancora l'app di prima.
 * È la stessa pagina del telefono in versione ridotta (/telefono?modo=piccola), in una finestra trasparente tutta sua:
 * non tocca l'app intera, che resta com'era.
 */
class Piccola : Activity() {

    companion object {
        /** La versione piccola è sullo schermo (da lì si possono aprire le altre app anche senza permessi in più). */
        @Volatile var aperta = false
        @Volatile private var attuale: java.lang.ref.WeakReference<Piccola>? = null

        /** Un comando per la sua pagina, se è aperta e pronta («riattacca» arrivato dal PC). */
        fun allaPagina(codice: String) {
            val p = attuale?.get() ?: return
            p.runOnUiThread { if (p.paginaPronta && !p.isDestroyed) p.web.evaluateJavascript(codice, null) }
        }
    }

    private lateinit var web: WebView
    private lateinit var attesa: TextView
    private val chiave = UUID.randomUUID().toString()
    @Volatile private var hostAttuale = ""
    @Volatile private var visibile = false
    private var paginaPronta = false
    private val perLaPagina = mutableListOf<String>()
    private var ultimiMargini = ""
    private var ascolto: Ascolto? = null
    private var sblocco = false
    private var ultimoAvvio = 0L

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // non ancora pronta (né collegata a un PC né scelta «da sola»): prima l'app intera
        if (!Impostazioni.solo(this) && Impostazioni.ponte(this) == null &&
            (Impostazioni.server(this).isBlank() || Impostazioni.biscotto(this) == null)) {
            startActivity(Intent(this, Principale::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            finish()
            return
        }
        Servizio.canali(this)
        attuale = java.lang.ref.WeakReference(this)
        window.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        val radice = FrameLayout(this)
        web = WebView(this).apply { setBackgroundColor(Color.TRANSPARENT) }
        radice.addView(web, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        // finché la pagina si carica (mezzo secondo, di solito): una scheda semplice che ascolta già
        attesa = TextView(this).apply {
            text = "Ti ascolto…"
            textSize = 16f
            setTextColor(0xFFECEBF2.toInt())
            setPadding(dp(24), dp(16), dp(24), dp(16))
            background = GradientDrawable().apply {
                cornerRadius = dp(30).toFloat()
                setColor(0xF2121016.toInt())
                setStroke(dp(2), 0xFFA855F7.toInt())
            }
        }
        radice.addView(attesa, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
            Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { bottomMargin = dp(48) })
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
            allowContentAccess = false
            userAgentString = "$userAgentString MorganaApp/${BuildConfig.VERSION_NAME}"
        }
        CookieManager.getInstance().setAcceptCookie(true)
        web.addJavascriptInterface(Ponte(), "MorganaApp")
        web.webViewClient = Navigazione()
        web.webChromeClient = object : WebChromeClient() {
            // qui si ascolta con il riconoscimento del telefono: la pagina non apre microfono né fotocamera da sé
            override fun onPermissionRequest(request: PermissionRequest) = request.deny()

            override fun onConsoleMessage(m: ConsoleMessage): Boolean {
                if (m.messageLevel() == ConsoleMessage.MessageLevel.ERROR) {
                    MorganaApp.annota(this@Piccola, "PICCOLA ${m.message().take(300)} (${m.sourceId().substringAfterLast('/')}:${m.lineNumber()})")
                }
                return false
            }
        }
        val inoltrata = nostro(intent) && intent.getBooleanExtra("inoltrata", false)
        val base = when {
            Impostazioni.solo(this) -> PagineLocali.INDIRIZZO.substringBefore('?') + "?solo=1&"
            Impostazioni.usaPonte(this) -> PagineLocali.INDIRIZZO_PC + "&"  // collegata senza Tailscale
            else -> Impostazioni.server(this) + "/telefono?"
        }
        web.loadUrl(base + "modo=piccola" + if (inoltrata) "&inoltrata=1" else "")
        // il PC può non rispondere affatto (spento, o senza la copia della pagina): si passa a quella dentro l'app
        if (Uri.parse(base).host != PagineLocali.HOST && Impostazioni.ponte(this) != null) web.postDelayed(seMuto, 5_000)
        avvia(intent)
    }

    private var arrivata = false
    private val seMuto = Runnable { if (!arrivata) apriDentro() }
    private fun apriDentro() {
        web.removeCallbacks(seMuto)
        Impostazioni.segnaConsegnata(this, false) // quello che le dici qui va poi portato al PC
        web.loadUrl(PagineLocali.INDIRIZZO_PC + "&modo=piccola")
    }

    private fun hostBuono(host: String) = host == Impostazioni.host(this) ||
        (host == PagineLocali.HOST && (Impostazioni.solo(this) || Impostazioni.ponte(this) != null))

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    /** Aperta da Morgana stessa (doppio tocco, tasto rapido, widget, l'app intera)? */
    private fun nostro(i: Intent?) = i?.getStringExtra("firma") == Impostazioni.firma(this)

    /** Ascolta subito se aperta come assistente (tasto Home, doppio tocco, tasto rapido, widget). */
    private fun avvia(i: Intent?) {
        // un promemoria o una «chiamata» di Morgana: te lo dice a voce (se squilla, prima la schermata della chiamata)
        if (nostro(i) && !i?.getStringExtra("promemoria").isNullOrBlank()) {
            val testo = i!!.getStringExtra("promemoria").orEmpty()
            val chiave = i.getStringExtra("chiave_promemoria").orEmpty()
            val squilla = i.getBooleanExtra("squilla", false)
            if (!squilla) Promemoria.risposto(this, chiave)
            perPagina("window.morganaDaApp&&morganaDaApp.promemoria&&morganaDaApp.promemoria(${JSONObject.quote(testo)}," +
                "${i.getBooleanExtra("chiamata", false)},$squilla,${JSONObject.quote(chiave)})")
            return
        }
        val daAscoltare = i?.action == Intent.ACTION_ASSIST || i?.action == "android.intent.action.VOICE_COMMAND" ||
            (nostro(i) && i?.getBooleanExtra("ascolta", false) == true)
        if (!daAscoltare) return
        val adesso = SystemClock.elapsedRealtime()
        if (adesso - ultimoAvvio < 1_500) return // il sistema e il doppio tocco insieme: una volta sola
        ultimoAvvio = adesso
        sbloccaPoi { ascoltaOTelefonata() }
    }

    /** Durante una telefonata vera Android non lascia sentire la voce alle altre app: allora il tasto per chiuderla. */
    private fun ascoltaOTelefonata() {
        if (Chiamate.inTelefonata(this)) {
            attesa.text = "Sei in una telefonata"
            perPagina("window.morganaDaApp&&morganaDaApp.telefonata&&morganaDaApp.telefonata(true)")
        } else {
            ascolta()
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        // richiamata mentre è già aperta: smette di parlare e ti riascolta
        perPagina("window.morganaDaApp&&morganaDaApp.daCapo&&morganaDaApp.daCapo()")
        avvia(intent)
    }

    /** A telefono bloccato Morgana non si usa: prima l'impronta o il PIN. */
    private fun sbloccaPoi(dopo: () -> Unit) {
        val km = getSystemService(KeyguardManager::class.java)
        if (!km.isKeyguardLocked) {
            dopo()
            return
        }
        sblocco = true
        km.requestDismissKeyguard(this, object : KeyguardManager.KeyguardDismissCallback() {
            override fun onDismissSucceeded() {
                sblocco = false
                dopo()
            }

            override fun onDismissCancelled() {
                sblocco = false
                finish()
            }

            override fun onDismissError() {
                sblocco = false
                finish()
            }
        })
    }

    private fun perPagina(codice: String, sePronta: Boolean = false) {
        if (paginaPronta) web.evaluateJavascript(codice, null)
        else if (!sePronta) perLaPagina += codice
    }

    private fun ascolta() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 8)
            return
        }
        val a = ascolto ?: Ascolto(this,
            stato = { s ->
                perPagina("window.morganaDaApp&&morganaDaApp.stato(${JSONObject.quote(s)})")
                if (!paginaPronta && s == "non_capito") attesa.text = "Non ho sentito: tocca il microfono"
            },
            parziale = { t ->
                perPagina("window.morganaDaApp&&morganaDaApp.parziale(${JSONObject.quote(t)})", sePronta = true)
                if (!paginaPronta) attesa.text = t
            },
            finale = { t -> perPagina("window.morganaDaApp&&morganaDaApp.detto(${JSONObject.quote(t)})") },
        ).also { ascolto = it }
        if (!a.disponibile()) {
            Toast.makeText(this, "Manca il riconoscimento vocale di Google: scrivimi pure.", Toast.LENGTH_LONG).show()
            return
        }
        (getSystemService(VIBRATOR_SERVICE) as android.os.Vibrator)
            .vibrate(android.os.VibrationEffect.createOneShot(30, android.os.VibrationEffect.DEFAULT_AMPLITUDE))
        a.avvia()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 8 && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) ascolta()
    }

    /** L'app intera (↗ nella scheda, o i permessi): si apre con dentro quello che vi siete appena detti. */
    private fun apriGrande(riprendi: Boolean = false, permessi: Boolean = false) {
        startActivity(Impostazioni.firmato(this, Intent(this, Principale::class.java)
            .putExtra("riprendi", riprendi).putExtra("permessi", permessi)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)))
        finish()
    }

    override fun onResume() {
        super.onResume()
        visibile = true
        aperta = true
        web.onResume()
    }

    override fun onPause() {
        visibile = false
        aperta = false
        ascolto?.ferma()
        web.onPause()
        CookieManager.getInstance().flush()
        super.onPause()
    }

    // sparisce appena non si vede più (sei passato a un'altra app, hai spento lo schermo): la prossima volta riparte pulita
    override fun onStop() {
        super.onStop()
        if (!sblocco && !isChangingConfigurations && !isFinishing) finish()
    }

    override fun onDestroy() {
        ascolto?.ferma()
        if (::web.isInitialized) {
            web.stopLoading()
            web.destroy()
        }
        super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() = finish()

    private inner class Navigazione : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val u = request.url
            if ((u.scheme == "https" || u.scheme == "http") && hostBuono(u.host ?: "")) return false
            if (u.scheme == "morgana") return true
            Principale.apriFuori(this@Piccola, u) // telefono, WhatsApp, mappe, siti: con le app del telefono
            return true
        }

        // da sola: la pagina la dà l'app stessa
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): android.webkit.WebResourceResponse? =
            PagineLocali.risposta(this@Piccola, request.url)  // (solo per l'indirizzo finto dell'app)

        override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
            hostAttuale = Uri.parse(url).host ?: ""
            paginaPronta = false
        }

        override fun onPageCommitVisible(view: WebView, url: String) {
            arrivata = true
            view.removeCallbacks(seMuto)
        }

        override fun onRenderProcessGone(view: WebView, detail: android.webkit.RenderProcessGoneDetail): Boolean {
            MorganaApp.annota(this@Piccola, "PICCOLA chiusa dal telefono (${if (detail.didCrash()) "errore" else "memoria finita"})")
            paginaPronta = false
            finish()
            return true
        }

        override fun onPageFinished(view: WebView, url: String) {
            hostAttuale = Uri.parse(url).host ?: ""
            if (!hostBuono(hostAttuale)) return
            view.evaluateJavascript("window.__morganaChiave='$chiave';window.dispatchEvent(new Event('morgana-app'));", null)
            if (ultimiMargini.isNotEmpty()) view.evaluateJavascript(ultimiMargini, null)
            paginaPronta = true
            perLaPagina.forEach { view.evaluateJavascript(it, null) } // quello che hai detto mentre si caricava
            perLaPagina.clear()
            attesa.visibility = View.GONE
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (!request.isForMainFrame) return
            if (Impostazioni.ponte(this@Piccola) != null && request.url.host != PagineLocali.HOST) {
                apriDentro()
                return
            }
            view.visibility = View.INVISIBLE
            attesa.visibility = View.VISIBLE
            attesa.text = "Non raggiungo Morgana: controlla internet."
            attesa.postDelayed({ finish() }, 4_000)
        }
    }

    // --- Il ponte con la pagina: come nell'app intera, più chiudersi e aprire l'app intera ---------------------------
    inner class Ponte {
        private fun buona(k: String) = k == chiave && hostBuono(hostAttuale)

        @JavascriptInterface
        fun esegui(k: String, json: String): String =
            if (!buona(k)) JSONObject().put("ok", false).put("testo", "non autorizzato").toString()
            else Principale.daPagina(this@Piccola, json)

        // a telefono bloccato (una chiamata di Morgana arrivata sullo schermo di blocco) prima si sblocca
        @JavascriptInterface
        fun ascolta(k: String) {
            if (buona(k)) runOnUiThread { if (visibile) sbloccaPoi { ascoltaOTelefonata() } }
        }

        @JavascriptInterface
        fun promemoria(k: String, json: String): Boolean = buona(k) && Promemoria.daPagina(this@Piccola, json)

        @JavascriptInterface
        fun togliPromemoria(k: String, testo: String): Int = if (buona(k)) Promemoria.togli(this@Piccola, testo.take(200)) else 0

        @JavascriptInterface
        fun suona(k: String): Boolean = buona(k) && Suonerie.suona(this@Piccola)

        @JavascriptInterface
        fun smetti(k: String) {
            if (buona(k)) Suonerie.smetti(this@Piccola)
        }

        /** 🎵 La scelta della suoneria: nell'app intera (la scelta tra le suonerie del telefono ha bisogno di lei). */
        @JavascriptInterface
        fun scegliSuoneria(k: String) {
            if (buona(k)) runOnUiThread {
                startActivity(Impostazioni.firmato(this@Piccola, Intent(this@Piccola, Principale::class.java)
                    .putExtra("suoneria", true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)))
                finish()
            }
        }

        @JavascriptInterface
        fun rispostoPromemoria(k: String, chiave: String) {
            if (buona(k)) Promemoria.risposto(this@Piccola, chiave)
        }

        @JavascriptInterface
        fun modo(): String = Impostazioni.modo(this@Piccola) ?: ""

        @JavascriptInterface
        fun condividi(k: String) {
            if (buona(k)) runOnUiThread { Condividi.apri(this@Piccola) }
        }

        /** Lo schermo che avevi davanti (testo e foto), se l'hai chiamata tenendo premuto il tasto Home. */
        @JavascriptInterface
        fun schermo(k: String): String = if (buona(k)) Schermo.json().toString() else "{}"

        /** Un pezzo dello schermo (JPEG in base64) a Google Lens. */
        @JavascriptInterface
        fun lens(k: String, base64: String) {
            if (!buona(k)) return
            val jpeg = try { android.util.Base64.decode(base64.substringAfter(","), android.util.Base64.DEFAULT) } catch (e: Exception) { return }
            if (jpeg.size > 8_000_000) return
            runOnUiThread { Condividi.lens(this@Piccola, jpeg) }
        }

        @JavascriptInterface
        fun chiamaNumero(k: String, numero: String, nome: String) {
            if (buona(k)) runOnUiThread { if (visibile) Azioni.confermaChiamata(this@Piccola, numero, nome) }
        }

        @JavascriptInterface
        fun fermaAscolto(k: String) {
            if (buona(k)) runOnUiThread { ascolto?.ferma() }
        }

        @JavascriptInterface
        fun vocabolario(k: String, json: String) {
            if (buona(k)) Impostazioni.impostaVocabolario(this@Piccola, json)
        }

        /** La Plancia anche a voce dalla versione piccola («ho bevuto due caffè», «ho speso 12 euro»). */
        @JavascriptInterface
        fun planciaDati(k: String): String = if (buona(k)) Plancia.dati(this@Piccola) else ""

        @JavascriptInterface
        fun planciaSalva(k: String, json: String): Boolean = buona(k) && Plancia.salva(this@Piccola, json)

        /** Le chiavi del collegamento senza Tailscale: solo alla pagina dell'app collegata al PC. */
        @JavascriptInterface
        fun ponte(k: String): String = if (buona(k) && hostAttuale == PagineLocali.HOST) Impostazioni.ponte(this@Piccola) ?: "" else ""

        /** Come va il ponte: se non trova il PC ma l'indirizzo di sempre risponde, dalla prossima volta si parte da lì. */
        @JavascriptInterface
        fun ponteStato(k: String, stato: String) {
            if (!buona(k) || hostAttuale != PagineLocali.HOST) return
            if (stato == "diretto" || stato == "riserva") Impostazioni.segnaPonteVivo(this@Piccola, true)
            else if (stato == "spento" && Impostazioni.ponteVivo(this@Piccola)) Thread {
                if (Principale.pcRisponde(this@Piccola)) Impostazioni.segnaPonteVivo(this@Piccola, false)
            }.start()
        }

        @JavascriptInterface
        fun salvaFile(k: String, nome: String, tipo: String, base64: String): String =
            if (buona(k)) Salvataggi.nellaGalleria(this@Piccola, nome, tipo, base64) else ""

        @JavascriptInterface
        fun trasloco(): String = if (hostAttuale == PagineLocali.HOST && Impostazioni.ponte(this@Piccola) != null)
            Impostazioni.prendiTrasloco(this@Piccola) ?: "" else ""

        @JavascriptInterface
        fun chiudiPiccola(k: String) {
            if (buona(k)) runOnUiThread { finish() }
        }

        @JavascriptInterface
        fun espandi(k: String) {
            if (buona(k)) runOnUiThread { apriGrande(riprendi = true) }
        }

        @JavascriptInterface
        fun permessi(k: String) {
            if (buona(k)) runOnUiThread { apriGrande(permessi = true) }
        }

        @JavascriptInterface
        fun assistente(k: String) {
            if (buona(k)) runOnUiThread { Principale.apriSceltaAssistente(this@Piccola) }
        }

        @JavascriptInterface
        fun versione(): String = BuildConfig.VERSION_NAME

        @JavascriptInterface
        fun collegataAlPc(): Boolean = Servizio.connesso
    }
}
