package it.morgana.app

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.ParcelFileDescriptor
import android.speech.RecognizerIntent
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import android.system.StructPollfd
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.ByteArrayOutputStream
import java.util.concurrent.TimeUnit
import kotlin.math.sqrt

/**
 * Una copia della frase detta a Morgana, per il PC: così impara la voce dell'utente anche dal telefono.
 *
 * Il riconoscimento vocale di Google non dà l'audio. Da Android 13 però gli si può passare il microfono già aperto
 * (RecognizerIntent.EXTRA_AUDIO_SOURCE): l'app registra lei, passa l'audio al riconoscimento e ne tiene una copia.
 * Se il riconoscimento del telefono non lo accetta (e apre il microfono da sé), dopo il primo tentativo andato male la
 * copia si spegne da sola per sempre (si riaccende a mano in ⚙️) e Morgana ascolta come prima.
 * La copia va al PC solo con l'app collegata al PC con il codice, solo se la frase è stata capita, mai più di una
 * ogni 30 secondi né più di 40 al giorno.
 */
class CopiaVoce private constructor(
    private val registratore: AudioRecord,
    private val lettura: ParcelFileDescriptor,
    private val scrittura: ParcelFileDescriptor,
) {
    companion object {
        const val FREQUENZA = 16_000
        private const val PEZZO = 3_200          // 0,1 s di audio (sotto i 4096 byte: la scrittura nel tubo non si blocca)
        private const val MASSIMO = FREQUENZA * 2 * 20  // al massimo 20 secondi tenuti
        private val client by lazy { OkHttpClient.Builder().callTimeout(20, TimeUnit.SECONDS).build() }
        @Volatile private var ultimoInvio = 0L

        /** Si può provare? (Android 13+, accesa, collegata a un PC, non già scoperta incompatibile) */
        fun usabile(c: Context): Boolean = Build.VERSION.SDK_INT >= 33 && Impostazioni.voceAlPc(c) &&
            !Impostazioni.solo(c) && Impostazioni.biscotto(c) != null

        /** Apre il microfono e il «tubo» verso il riconoscimento; null se non si può (allora si ascolta come prima). */
        @SuppressLint("MissingPermission")
        fun apri(c: Context): CopiaVoce? {
            if (!usabile(c)) return null
            return try {
                val minimo = AudioRecord.getMinBufferSize(FREQUENZA, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
                val r = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, FREQUENZA, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, maxOf(minimo, PEZZO * 4))
                if (r.state != AudioRecord.STATE_INITIALIZED) {
                    r.release()
                    return null
                }
                val tubo = ParcelFileDescriptor.createPipe()
                CopiaVoce(r, tubo[0], tubo[1])
            } catch (e: Exception) {
                null
            }
        }

        /** Il volume (0..1) di un pezzo di audio. */
        fun livello(pcm: ByteArray, n: Int): Double {
            var somma = 0.0
            var i = 0
            while (i + 1 < n) {
                val v = ((pcm[i + 1].toInt() shl 8) or (pcm[i].toInt() and 0xFF)).toShort() / 32768.0
                somma += v * v
                i += 2
            }
            return if (n >= 2) sqrt(somma / (n / 2)) else 0.0
        }

        /**
         * Dopo una frase: va tutto bene, o il riconoscimento di questo telefono non accetta l'audio dell'app?
         * Sospetto solo se l'app ha sentito parlare ma il riconoscimento non ha capito niente (nemmeno a metà), e non
         * è mai riuscito prima con la copia (se è riuscito almeno una volta, era solo una frase non capita).
         */
        fun incompatibile(appHaSentito: Boolean, capitoQualcosa: Boolean, riusciteprima: Int, erroreAudio: Boolean): Boolean =
            erroreAudio || (appHaSentito && !capitoQualcosa && riusciteprima == 0)

        /** Il WAV (16 kHz, mono) della frase, per il PC. */
        fun wav(pcm: ByteArray): ByteArray {
            val o = ByteArrayOutputStream(pcm.size + 44)
            fun i32(v: Int) = o.write(byteArrayOf(v.toByte(), (v shr 8).toByte(), (v shr 16).toByte(), (v shr 24).toByte()))
            fun i16(v: Int) = o.write(byteArrayOf(v.toByte(), (v shr 8).toByte()))
            o.write("RIFF".toByteArray()); i32(36 + pcm.size); o.write("WAVEfmt ".toByteArray())
            i32(16); i16(1); i16(1); i32(FREQUENZA); i32(FREQUENZA * 2); i16(2); i16(16)
            o.write("data".toByteArray()); i32(pcm.size); o.write(pcm)
            return o.toByteArray()
        }

        /** Al PC (solo il telefono collegato con il codice la può mandare: il PC controlla il gettone). */
        fun manda(c: Context, pcm: ByteArray) {
            val adesso = System.currentTimeMillis()
            val prefs = c.getSharedPreferences("morgana", Context.MODE_PRIVATE)
            val giorno = adesso / 86_400_000L
            val oggi = if (prefs.getLong("copia_voce_giorno", 0) == giorno) prefs.getInt("copia_voce_oggi", 0) else 0
            if (adesso - ultimoInvio < 30_000 || oggi >= 40) return
            if (pcm.size < FREQUENZA * 2 * 3 / 2) return  // meno di 1,5 secondi: troppo poco per riconoscere una voce
            val biscotto = Impostazioni.biscotto(c) ?: return
            val server = Impostazioni.server(c).takeIf { it.startsWith("https://") } ?: return
            ultimoInvio = adesso
            prefs.edit().putLong("copia_voce_giorno", giorno).putInt("copia_voce_oggi", oggi + 1).apply()
            Thread {
                try {
                    val corpo = MultipartBody.Builder().setType(MultipartBody.FORM)
                        .addFormDataPart("audio", "frase.wav", wav(pcm).toRequestBody("audio/wav".toMediaType()))
                        .build()
                    client.newCall(Request.Builder().url("$server/api/voce_telefono/campione").post(corpo)
                        .header("Cookie", biscotto).header("User-Agent", "MorganaApp/${BuildConfig.VERSION_NAME}").build())
                        .execute().close()
                } catch (e: Exception) {
                    // PC non raggiungibile: questa frase non serve, ne arriveranno altre
                }
            }.start()
        }
    }

    @Volatile private var attiva = false
    @Volatile private var tuboAperto = true
    private var filo: Thread? = null
    /** Chiamata quando l'app chiude il tubo da sola (hai finito di parlare, o 25 secondi): il riconoscimento deve finire. */
    @Volatile var finitoDiParlare: (() -> Unit)? = null
    private val copia = ByteArrayOutputStream()
    /** Quanti pezzi con voce (sopra il rumore di fondo) ha sentito l'app. */
    @Volatile var pezziConVoce = 0
        private set
    @Volatile var pezziNonZero = 0
        private set

    /** Da mettere nella richiesta al riconoscimento: l'audio arriva dall'app. */
    fun prepara(i: Intent): Intent = i.putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, lettura)
        .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
        .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
        .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, FREQUENZA)

    fun avvia() {
        attiva = true
        registratore.startRecording()
        filo = Thread {
            val buf = ByteArray(PEZZO)
            var fondo = 0.004
            var pezzi = 0
            var silenzioDa = -1
            val fd = scrittura.fileDescriptor
            while (attiva) {
                val n = registratore.read(buf, 0, PEZZO)
                if (n <= 0) continue
                pezzi++
                if (copia.size() < MASSIMO) copia.write(buf, 0, n)
                val v = livello(buf, n)
                if (v > 0.0) pezziNonZero++
                if (v > maxOf(0.02, fondo * 3)) { pezziConVoce++; silenzioDa = -1 }
                else { fondo = fondo * 0.95 + v * 0.05; if (silenzioDa < 0) silenzioDa = pezzi }
                // finito di parlare (2,2 s di silenzio dopo la voce) o 25 secondi: fine dell'audio per il riconoscimento
                // (di solito ha già finito da solo; se aspettasse la fine del «file», così la trova)
                val finito = (haSentitoParlare && silenzioDa > 0 && pezzi - silenzioDa >= 22) || pezzi >= 250
                if (finito && tuboAperto) {
                    tuboAperto = false
                    try { scrittura.close() } catch (e: Exception) { /* già chiuso */ }
                    finitoDiParlare?.invoke()
                }
                // al riconoscimento: solo se il tubo ha posto (se ha smesso di leggere, non si resta bloccati)
                if (tuboAperto) try {
                    val p = StructPollfd().apply { this.fd = fd; events = OsConstants.POLLOUT.toShort() }
                    if (Os.poll(arrayOf(p), 200) > 0 && (p.revents.toInt() and OsConstants.POLLOUT) != 0) Os.write(fd, buf, 0, n)
                } catch (e: ErrnoException) {
                    tuboAperto = false // il riconoscimento ha chiuso: si continua solo a tenere la copia
                } catch (e: Exception) {
                    tuboAperto = false
                }
            }
        }.apply { isDaemon = true; start() }
    }

    /** Ferma tutto e restituisce l'audio tenuto. */
    fun chiudi(): ByteArray {
        attiva = false
        try { filo?.join(500) } catch (e: InterruptedException) { /* basta così */ }
        try { registratore.stop() } catch (e: Exception) { /* già fermo */ }
        registratore.release()
        for (p in listOf(scrittura, lettura)) try { p.close() } catch (e: Exception) { /* già chiuso */ }
        return copia.toByteArray()
    }

    /** L'app ha sentito parlare (almeno mezzo secondo di voce)? */
    val haSentitoParlare get() = pezziConVoce >= 5

    /** Solo zeri: il microfono era di un'altra app. */
    val soloZeri get() = pezziNonZero == 0
}
