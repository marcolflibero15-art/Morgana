package it.morgana.app

import android.content.Context
import android.provider.ContactsContract
import java.text.Normalizer

/**
 * Tra le frasi che il riconoscimento ha capito, quella giusta: di solito la più sicura, ma se un'altra contiene le parole
 * che contano per l'utente (i nomi della rubrica, i posti, i giochi e le cose delle sue liste) si sceglie quella.
 * «chiama nono» / «chiama nonno»: con «Nonno» in rubrica vince la seconda.
 */
object Scelta {
    private const val PREMIO = 0.12       // per ogni parola nota trovata
    private const val PREMIO_MAX = 0.3
    @Volatile private var contatti: List<String> = emptyList()
    @Volatile private var contattiQuando = 0L

    fun normalizza(t: String): String =
        Normalizer.normalize(t.lowercase(), Normalizer.Form.NFD).replace(Regex("\\p{Mn}+"), "")
            .replace(Regex("[^\\p{L}\\p{N}]+"), " ").trim()

    /** Quante parole note contiene la frase (le parole di più parole devono esserci tutte, di seguito). */
    fun note(frase: String, parole: Collection<String>): Int {
        val f = " ${normalizza(frase)} "
        return parole.count { p -> normalizza(p).takeIf { it.length >= 3 }?.let { f.contains(" $it ") } ?: false }
    }

    /** L'indice della frase migliore. `sicurezze` può mancare (alcuni telefoni non la danno): allora conta l'ordine. */
    fun migliore(frasi: List<String>, sicurezze: FloatArray?, parole: Collection<String>): Int {
        if (frasi.size <= 1) return 0
        val buone = sicurezze != null && sicurezze.size == frasi.size && sicurezze.any { it > 0f }
        return frasi.indices.maxByOrNull { i ->
            val base = if (buone) sicurezze!![i].toDouble() else 1.0 - i * 0.04
            base + minOf(PREMIO_MAX, note(frasi[i], parole) * PREMIO)
        } ?: 0
    }

    /** Le parole note: quelle che manda la pagina più i nomi della rubrica (se c'è il permesso), riletti ogni ora. */
    fun parole(c: Context): List<String> {
        val adesso = System.currentTimeMillis()
        if (adesso - contattiQuando > 3_600_000) {
            contattiQuando = adesso
            contatti = try {
                if (c.checkSelfPermission(android.Manifest.permission.READ_CONTACTS) != android.content.pm.PackageManager.PERMISSION_GRANTED) emptyList()
                else c.contentResolver.query(ContactsContract.Contacts.CONTENT_URI, arrayOf(ContactsContract.Contacts.DISPLAY_NAME_PRIMARY),
                    null, null, "${ContactsContract.Contacts.TIMES_CONTACTED} DESC")?.use { cur ->
                    val nomi = mutableListOf<String>()
                    while (cur.moveToNext() && nomi.size < 150) cur.getString(0)?.trim()?.takeIf { it.length in 3..30 }?.let { nomi += it }
                    nomi
                } ?: emptyList()
            } catch (e: Exception) {
                emptyList()
            }
        }
        return (Impostazioni.vocabolario(c) + contatti).distinct()
    }
}
