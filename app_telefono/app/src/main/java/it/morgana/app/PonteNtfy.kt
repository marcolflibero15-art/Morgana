package it.morgana.app

import android.content.Context
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.security.SecureRandom
import java.util.Base64
import java.util.concurrent.TimeUnit
import java.util.zip.Deflater
import java.util.zip.Inflater
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Il collegamento senza Tailscale, dalla parte del servizio dell'app (vedi morgana/ponte.py e web/ponte.js): i messaggi
 * con il PC passano da ntfy.sh, cifrati con la chiave di questo telefono (AES-256-GCM, compressi, con l'ora e un numero a
 * caso: un messaggio vale una volta sola e solo per pochi minuti). Chi gestisce ntfy vede solo lettere a caso.
 */
object PonteNtfy {
    const val VALIDITA_MS = 600_000L
    class Config(val ntfy: String, val pc: String, val tel: String, val chiave: ByteArray, val gettone: String)

    private val caso = SecureRandom()
    private val visti = LinkedHashMap<String, Long>()
    private val client by lazy { OkHttpClient.Builder().callTimeout(30, TimeUnit.SECONDS).build() }

    fun config(c: Context): Config? = leggi(Impostazioni.ponte(c))

    fun leggi(json: String?): Config? = try {
        val j = JSONObject(json ?: return null)
        Config(j.optString("ntfy", "https://ntfy.sh").trimEnd('/'), j.getString("pc"), j.getString("tel"),
            deb64(j.getString("chiave")), j.getString("gettone")).takeIf { it.chiave.size == 32 }
    } catch (e: Exception) {
        null
    }

    private fun b64(b: ByteArray) = Base64.getUrlEncoder().withoutPadding().encodeToString(b)
    private fun deb64(s: String) = Base64.getUrlDecoder().decode(s.trim().trimEnd('='))

    fun cifra(chiave: ByteArray, canale: String, dati: JSONObject, adesso: Long = System.currentTimeMillis()): String {
        val n = ByteArray(8).also { caso.nextBytes(it) }.joinToString("") { "%02x".format(it) }
        val piano = JSONObject(dati.toString()).put("ts", adesso).put("n", n).toString().toByteArray()
        val d = Deflater(9, true)
        d.setInput(piano)
        d.finish()
        val compresso = ByteArrayOutputStream()
        val buf = ByteArray(4096)
        while (!d.finished()) compresso.write(buf, 0, d.deflate(buf))
        d.end()
        val nonce = ByteArray(12).also { caso.nextBytes(it) }
        val cifr = Cipher.getInstance("AES/GCM/NoPadding")
        cifr.init(Cipher.ENCRYPT_MODE, SecretKeySpec(chiave, "AES"), GCMParameterSpec(128, nonce))
        cifr.updateAAD(canale.toByteArray())
        return b64(nonce + cifr.doFinal(compresso.toByteArray()))
    }

    /** Il messaggio, se è davvero del PC (con la chiave di questo telefono), recente e mai visto; se no null. */
    fun decifra(chiave: ByteArray, canale: String, testo: String, adesso: Long = System.currentTimeMillis()): JSONObject? {
        val dati = try {
            val grezzo = deb64(testo)
            val cifr = Cipher.getInstance("AES/GCM/NoPadding")
            cifr.init(Cipher.DECRYPT_MODE, SecretKeySpec(chiave, "AES"), GCMParameterSpec(128, grezzo.copyOfRange(0, 12)))
            cifr.updateAAD(canale.toByteArray())
            val compresso = cifr.doFinal(grezzo.copyOfRange(12, grezzo.size))
            val inf = Inflater(true)
            inf.setInput(compresso)
            val fuori = ByteArrayOutputStream()
            val buf = ByteArray(4096)
            while (!inf.finished()) {
                val n = inf.inflate(buf)
                if (n == 0 && (inf.needsInput() || inf.needsDictionary())) break
                fuori.write(buf, 0, n)
            }
            inf.end()
            JSONObject(String(fuori.toByteArray()))
        } catch (e: Exception) {
            return null
        }
        val n = dati.optString("n")
        synchronized(visti) {
            if (n.isEmpty() || Math.abs(adesso - dati.optLong("ts")) > VALIDITA_MS || visti.containsKey(n)) return null
            visti[n] = adesso
            if (visti.size > 1000) visti.keys.take(200).toList().forEach { visti.remove(it) }
        }
        return dati
    }

    /** Un messaggio al PC (sul suo canale). Da chiamare fuori dal filo principale. */
    fun pubblica(cfg: Config, dati: JSONObject): Boolean = try {
        client.newCall(Request.Builder().url("${cfg.ntfy}/${cfg.pc}")
            .post(cifra(cfg.chiave, cfg.pc, dati).toRequestBody("text/plain".toMediaType())).build()).execute().use { it.isSuccessful }
    } catch (e: Exception) {
        false
    }
}
