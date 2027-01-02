package it.morgana.app

import android.app.assist.AssistContent
import android.app.assist.AssistStructure
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.service.voice.VoiceInteractionService
import android.service.voice.VoiceInteractionSession
import android.service.voice.VoiceInteractionSessionService
import android.speech.RecognitionListener
import android.speech.RecognitionService
import android.speech.SpeechRecognizer

/**
 * Morgana come assistente vero del telefono (come Gemini): tenendo premuto il tasto Home Android la chiama con lo
 * schermo che avevi davanti (testo e foto, se nelle impostazioni dell'assistente sono permessi). Si apre la versione
 * piccola, sopra l'app, che può parlarti di quello schermo, cercare una sua parte con Google Lens o trovare un prodotto.
 */
class AssistenteMorgana : VoiceInteractionService()

class SessioniMorgana : VoiceInteractionSessionService() {
    override fun onNewSession(args: Bundle?): VoiceInteractionSession = SessioneMorgana(this)
}

class SessioneMorgana(c: Context) : VoiceInteractionSession(c) {
    private val h = Handler(Looper.getMainLooper())

    override fun onCreate() {
        super.onCreate()
        setUiEnabled(false) // la sua finestra non serve: si apre la versione piccola di Morgana
    }

    override fun onShow(args: Bundle?, showFlags: Int) {
        super.onShow(args, showFlags)
        Schermo.pulisci()
        val i = Impostazioni.firmato(context, Intent(context, Piccola::class.java)
            .putExtra("ascolta", true).putExtra("schermo", true))
        try {
            startAssistantActivity(i)
        } catch (e: Exception) {
            context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
        h.postDelayed({ hide() }, 5_000) // il tempo che Android le passi lo schermo
    }

    @Deprecated("Deprecated in Java")
    override fun onHandleAssist(data: Bundle?, structure: AssistStructure?, content: AssistContent?) {
        structure?.let { Schermo.daStruttura(it) }
    }

    @Deprecated("Deprecated in Java")
    override fun onHandleScreenshot(screenshot: Bitmap?) {
        screenshot?.let { Schermo.daImmagine(it) }
    }

    override fun onHide() {
        h.removeCallbacksAndMessages(null)
        super.onHide()
    }
}

/**
 * Un assistente vero deve offrire anche il «riconoscimento vocale» al telefono: questo lo passa a quello di Google (o a
 * un altro già presente), così la voce nelle altre app funziona come prima.
 */
class RiconoscimentoMorgana : RecognitionService() {
    private var vero: SpeechRecognizer? = null

    private fun bersaglio(): ComponentName? {
        val servizi = packageManager.queryIntentServices(Intent(SERVICE_INTERFACE), 0)
            .filter { it.serviceInfo.packageName != packageName }
        val preferiti = listOf("com.google.android.googlequicksearchbox", "com.google.android.tts", "com.google.android.as")
        val scelto = preferiti.firstNotNullOfOrNull { p -> servizi.firstOrNull { it.serviceInfo.packageName == p } } ?: servizi.firstOrNull()
        return scelto?.let { ComponentName(it.serviceInfo.packageName, it.serviceInfo.name) }
    }

    override fun onStartListening(intent: Intent, cb: Callback) {
        val dove = bersaglio()
        if (dove == null) {
            prova { cb.error(SpeechRecognizer.ERROR_CLIENT) }
            return
        }
        vero?.destroy()
        val sr = SpeechRecognizer.createSpeechRecognizer(this, dove)
        vero = sr
        sr.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(p: Bundle?) = prova { cb.readyForSpeech(p ?: Bundle()) }
            override fun onBeginningOfSpeech() = prova { cb.beginningOfSpeech() }
            override fun onRmsChanged(v: Float) = prova { cb.rmsChanged(v) }
            override fun onBufferReceived(b: ByteArray?) = prova { b?.let { cb.bufferReceived(it) } }
            override fun onEndOfSpeech() = prova { cb.endOfSpeech() }
            override fun onError(e: Int) = prova { cb.error(e) }
            override fun onResults(r: Bundle?) = prova { cb.results(r ?: Bundle()) }
            override fun onPartialResults(r: Bundle?) = prova { cb.partialResults(r ?: Bundle()) }
            override fun onEvent(t: Int, p: Bundle?) {}
        })
        sr.startListening(intent)
    }

    override fun onCancel(cb: Callback) {
        vero?.cancel()
    }

    override fun onStopListening(cb: Callback) {
        vero?.stopListening()
    }

    override fun onDestroy() {
        vero?.destroy()
        vero = null
        super.onDestroy()
    }

    private fun prova(f: () -> Unit) {
        try {
            f()
        } catch (e: Exception) {
            // chi ascoltava se n'è andato
        }
    }
}
