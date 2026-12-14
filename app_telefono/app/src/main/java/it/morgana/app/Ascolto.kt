package it.morgana.app

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognitionService
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer

/**
 * Ascolta una frase con il riconoscimento vocale del telefono: niente da installare, funziona anche con il PC spento.
 * `stato`: "ascolto", "fine", "non_capito"; `parziale`: il testo mentre parli; `finale`: la frase.
 *
 * Per capire meglio:
 * - usa il riconoscimento di Google quando c'è (il più preciso in italiano), non quello che il telefono ha scelto da
 *   solo: scegliendo un'altra app come assistente, alcuni telefoni passano a uno peggiore;
 * - aspetta pause più lunghe prima di decidere che hai finito (non ti taglia a metà frase);
 * - tra le frasi che ha capito sceglie quella di cui è più sicuro;
 * - parte un attimo dopo la vibrazione (che non deve sentire), e se non sente niente subito riprova una volta da solo.
 */
class Ascolto(
    private val c: Context,
    private val stato: (String) -> Unit,
    private val parziale: (String) -> Unit,
    private val finale: (String) -> Unit,
    // il volume della voce (in dB, come lo dà il riconoscimento): per la luce della modalità voce
    private val livello: (Float) -> Unit = {},
) {
    private var ultimoLivello = 0L
    private var r: SpeechRecognizer? = null
    private val h = Handler(Looper.getMainLooper())
    private var iniziato = 0L
    private var riprovato = false
    private var parlato = false
    // la copia della frase per il PC (vedi CopiaVoce): solo dove il telefono lo permette
    private var copia: CopiaVoce? = null
    private var capito = false
    // per chiudere la frase appena è finita (vedi FineFrase)
    private var ultimeParole = ""
    private var ultimaParola = 0L
    private var ultimaVoce = 0L
    private var fondo = 100f
    private val seFinita = object : Runnable {
        override fun run() {
            val adesso = SystemClock.elapsedRealtime()
            if (FineFrase.parlaAncora(adesso - ultimaVoce, adesso - ultimaParola)) {
                h.postDelayed(this, 300)
                return
            }
            try {
                r?.stopListening() // «ho finito»: il riconoscimento dà subito la frase
            } catch (e: Exception) {
                // già finito da solo
            }
        }
    }

    /** La copia non funziona su questo telefono: spenta per sempre, e si riascolta come prima (una volta sola). */
    private fun copiaNonVa(perche: String) {
        Impostazioni.segnaCopiaVoceNonVa(c)
        MorganaApp.annota(c, "COPIA VOCE spenta: $perche")
        ferma()
        stato("ripeti")
        h.postDelayed({ parti() }, 300)
    }

    private fun chiudiCopia(): Pair<CopiaVoce, ByteArray>? {
        val cv = copia ?: return null
        copia = null
        return cv to cv.chiudi()
    }

    fun disponibile() = SpeechRecognizer.isRecognitionAvailable(c)

    /** Il riconoscimento di Google, se è sul telefono (app Google o Servizi vocali di Google). */
    private fun google(): ComponentName? {
        val servizi = c.packageManager.queryIntentServices(Intent(RecognitionService.SERVICE_INTERFACE), 0)
        val preferiti = listOf("com.google.android.googlequicksearchbox", "com.google.android.tts", "com.google.android.as")
        for (p in preferiti) {
            servizi.firstOrNull { it.serviceInfo.packageName == p }?.let {
                return ComponentName(it.serviceInfo.packageName, it.serviceInfo.name)
            }
        }
        return null
    }

    fun avvia(ritardo: Long = 180) {
        ferma()
        riprovato = false
        h.postDelayed({ parti() }, ritardo) // la vibrazione è finita: non la sente come «rumore»
    }

    private fun parti() {
        ferma()
        parlato = false
        capito = false
        ultimeParole = ""
        ultimaVoce = 0L
        fondo = 100f
        iniziato = SystemClock.elapsedRealtime()
        val nuovo = try {
            google()?.let { SpeechRecognizer.createSpeechRecognizer(c, it) } ?: SpeechRecognizer.createSpeechRecognizer(c)
        } catch (e: Exception) {
            SpeechRecognizer.createSpeechRecognizer(c)
        }
        r = nuovo
        nuovo.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) = stato("ascolto")
            override fun onBeginningOfSpeech() {
                parlato = true
            }

            override fun onRmsChanged(rmsdB: Float) {
                fondo = minOf(fondo, rmsdB)
                val adesso = SystemClock.elapsedRealtime()
                if (rmsdB > fondo + 4) ultimaVoce = adesso
                if (adesso - ultimoLivello >= 120) { // al massimo 8 volte al secondo: basta per la luce
                    ultimoLivello = adesso
                    livello(rmsdB - fondo)
                }
            }
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onEvent(eventType: Int, params: Bundle?) {}

            override fun onPartialResults(partialResults: Bundle?) {
                partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                    ?.takeIf { it.isNotBlank() }?.let {
                        capito = true
                        parziale(it)
                        if (it != ultimeParole) {
                            ultimeParole = it
                            ultimaParola = SystemClock.elapsedRealtime()
                            h.removeCallbacks(seFinita)
                            h.postDelayed(seFinita, FineFrase.pausa(it))
                        }
                    }
            }

            override fun onResults(results: Bundle?) {
                val testo = migliore(results)
                val fatta = chiudiCopia()
                if (fatta != null && testo.isNotBlank()) {
                    val (cv, pcm) = fatta
                    if (cv.soloZeri) { // il riconoscimento ha usato il microfono da sé: la copia qui non serve mai
                        Impostazioni.segnaCopiaVoceNonVa(c)
                        MorganaApp.annota(c, "COPIA VOCE spenta: il riconoscimento apre il microfono da sé")
                    } else {
                        Impostazioni.segnaCopiaVoceRiuscita(c)
                        CopiaVoce.manda(c, pcm)
                    }
                }
                stato("fine")
                if (testo.isBlank()) stato("non_capito") else finale(testo)
                ferma()
            }

            override fun onError(error: Int) {
                val cv = chiudiCopia()?.first
                if (cv != null && CopiaVoce.incompatibile(cv.haSentitoParlare, capito, Impostazioni.copiaVoceRiuscite(c),
                        error == SpeechRecognizer.ERROR_AUDIO)) {
                    copiaNonVa("il riconoscimento di questo telefono non accetta l'audio dell'app (errore $error)")
                    return
                }
                val subito = SystemClock.elapsedRealtime() - iniziato < 2_500
                val daRiprovare = !riprovato && !parlato && (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY ||
                    error == SpeechRecognizer.ERROR_CLIENT || ((error == SpeechRecognizer.ERROR_NO_MATCH ||
                    error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) && subito))
                ferma()
                if (daRiprovare) { // un inciampo appena partito (succede): si riprova una volta, senza dirti niente
                    riprovato = true
                    h.postDelayed({ parti() }, 350)
                    return
                }
                stato("fine")
                if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) stato("non_capito")
            }
        })
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "it-IT")
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "it-IT")
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5) // più frasi tra cui scegliere (vedi Scelta)
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, false) // in rete capisce molto meglio
            // pause più lunghe prima di chiudere: «chiamami domani… alle tre» non si ferma a «domani»
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1800L)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1300L)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 1500L)
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, c.packageName)
        // le parole che contano per l'utente: da Android 13 il riconoscimento le può preferire già mentre ascolta
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            val note = Scelta.parole(c).take(100)
            if (note.isNotEmpty()) intent.putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, ArrayList(note))
        }
        // con la copia per il PC: l'audio lo registra l'app e lo passa al riconoscimento (vedi CopiaVoce)
        val cv = if (riprovato) null else CopiaVoce.apri(c)
        if (cv != null) {
            copia = cv
            cv.prepara(intent)
            cv.finitoDiParlare = {
                // hai finito di parlare: se il riconoscimento non risponde entro 5 secondi, la copia qui non va
                h.postDelayed({ if (copia === cv && r === nuovo) copiaNonVa("il riconoscimento non finisce con l'audio dell'app") }, 5_000)
            }
            cv.avvia()
        }
        try {
            nuovo.startListening(intent)
        } catch (e: Exception) {
            if (cv != null) copiaNonVa("avvio non riuscito (${e.javaClass.simpleName})") else throw e
        }
    }

    /** Tra le frasi capite, la più sicura; ma vince quella che contiene le parole che contano per l'utente (Scelta). */
    private fun migliore(results: Bundle?): String {
        val frasi = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
        if (frasi.isEmpty()) return ""
        val i = Scelta.migliore(frasi, results?.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES), Scelta.parole(c))
        return frasi[i].trim()
    }

    fun ferma() {
        h.removeCallbacksAndMessages(null)
        chiudiCopia()
        r?.let {
            try {
                it.cancel()
                it.destroy()
            } catch (e: Exception) {
                // già chiuso
            }
        }
        r = null
    }
}
