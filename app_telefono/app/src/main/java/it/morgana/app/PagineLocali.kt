package it.morgana.app

import android.content.Context
import android.net.Uri
import android.webkit.WebResourceResponse

/**
 * Morgana «da sola» (per chi non ha un PC con Morgana, per esempio gli amici a cui passi l'app): la stessa pagina del
 * telefono, ma dentro l'app stessa (cartella assets/web), senza bisogno di nessun PC. La pagina si apre all'indirizzo
 * finto https://morgana.locale/telefono: ogni richiesta a quell'indirizzo la serve l'app, niente va su internet.
 * Pensa con le chiavi gratuite (Groq, Gemini) che l'amico mette la prima volta: restano solo sul suo telefono.
 */
object PagineLocali {
    const val HOST = "morgana.locale"
    const val INDIRIZZO = "https://$HOST/telefono?solo=1"
    // collegata al PC senza Tailscale: la stessa pagina dell'app, che parla con il PC dal ponte (vedi web/ponte.js)
    const val INDIRIZZO_PC = "https://$HOST/telefono?pc=1"
    private val FILE = Regex("[A-Za-z0-9_-]+\\.(html|js|css|png|wav|json|webmanifest)")
    // le librerie 3D del laboratorio olografico (solo queste cartelle, solo file .js)
    private val LIBRERIE = Regex("lib/three/(?:build|addons/(?:loaders|math|utils))/[A-Za-z0-9_]+(?:\\.module)?\\.js")

    // lo squillo e le suonerie della pagina sono le stesse dell'app (res/raw, compresse): niente copie doppie
    private val SUONI = Regex("/static/(?:squillo|suonerie/(arpa|aurora|cristallo|galassia|impulso))\\.wav")

    fun risposta(c: Context, u: Uri): WebResourceResponse? {
        if (u.host != HOST) return null
        val p = u.path ?: "/"
        SUONI.matchEntire(p)?.let { m ->
            val nome = "suoneria_" + (m.groupValues[1].ifBlank { "classica" })
            val id = c.resources.getIdentifier(nome, "raw", c.packageName)
            return if (id == 0) vuota() else WebResourceResponse("audio/ogg", null, c.resources.openRawResource(id))
        }
        val file = when {
            p == "/" || p == "/telefono" -> "telefono.html"
            p.startsWith("/static/") -> p.removePrefix("/static/")
            else -> ""
        }
        if (!FILE.matches(file) && !LIBRERIE.matches(file)) return vuota()
        return try {
            val tipo = when (file.substringAfterLast('.')) {
                "html" -> "text/html"
                "js" -> "text/javascript"
                "css" -> "text/css"
                "png" -> "image/png"
                "wav" -> "audio/wav"
                else -> "application/json"
            }
            WebResourceResponse(tipo, "utf-8", c.assets.open("web/$file"))
        } catch (e: Exception) {
            vuota()
        }
    }

    // tutto il resto (le richieste per il PC: qui non c'è) risponde «non c'è», senza andare su internet
    private fun vuota() = WebResourceResponse("application/json", "utf-8", 404, "Not Found", mapOf(), "{}".byteInputStream())
}
