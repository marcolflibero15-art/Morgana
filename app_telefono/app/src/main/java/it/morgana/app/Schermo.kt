package it.morgana.app

import android.app.assist.AssistStructure
import android.graphics.Bitmap
import android.util.Base64
import org.json.JSONObject
import java.io.ByteArrayOutputStream

/**
 * Lo schermo che avevi davanti quando hai chiamato Morgana tenendo premuto il tasto Home (come «Chiedi informazioni
 * sullo schermo» di Gemini): il testo dell'app aperta e la sua foto. Li dà Android all'assistente, solo in quel momento
 * e solo se nelle impostazioni dell'assistente sono accesi «Usa testo sullo schermo» / «Usa screenshot».
 * Restano solo in memoria, per due minuti: non si salvano da nessuna parte.
 */
object Schermo {
    @Volatile var testo = ""
    @Volatile var app = ""
    @Volatile var immagine: ByteArray? = null
    @Volatile var quando = 0L

    fun pulisci() {
        testo = ""
        app = ""
        immagine = null
        quando = 0L
    }

    fun fresco() = System.currentTimeMillis() - quando < 120_000 && (testo.isNotBlank() || immagine != null)

    /** Tutto il testo visibile dell'app (etichette, paragrafi, campi), nell'ordine in cui si legge. */
    fun daStruttura(s: AssistStructure) {
        val b = StringBuilder()
        fun visita(n: AssistStructure.ViewNode) {
            if (b.length > 8000) return
            n.text?.toString()?.trim()?.takeIf { it.isNotEmpty() }?.let { b.append(it).append('\n') }
                ?: n.contentDescription?.toString()?.trim()?.takeIf { it.length > 2 }?.let { b.append(it).append('\n') }
            for (i in 0 until n.childCount) visita(n.getChildAt(i))
        }
        for (w in 0 until s.windowNodeCount) visita(s.getWindowNodeAt(w).rootViewNode)
        testo = b.toString().take(8000)
        app = s.activityComponent?.packageName.orEmpty()
        quando = System.currentTimeMillis()
    }

    fun daImmagine(bmp: Bitmap) {
        val lato = maxOf(bmp.width, bmp.height)
        val piccola = if (lato > 1400) Bitmap.createScaledBitmap(bmp, bmp.width * 1400 / lato, bmp.height * 1400 / lato, true) else bmp
        val out = ByteArrayOutputStream()
        piccola.compress(Bitmap.CompressFormat.JPEG, 82, out)
        immagine = out.toByteArray()
        quando = System.currentTimeMillis()
    }

    /** Per la pagina: {testo, app, immagine (data URL)}; vuoto se non c'è niente di recente. */
    fun json(): JSONObject {
        if (!fresco()) return JSONObject()
        val j = JSONObject().put("testo", testo).put("app", app)
        immagine?.let { j.put("immagine", "data:image/jpeg;base64," + Base64.encodeToString(it, Base64.NO_WRAP)) }
        return j
    }
}
