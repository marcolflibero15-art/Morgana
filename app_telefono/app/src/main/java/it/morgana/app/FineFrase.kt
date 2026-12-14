package it.morgana.app

/**
 * Quando una frase detta a Morgana è finita: se le parole non cambiano più da un po' e non si sente parlare, si chiude
 * subito, senza aspettare tutti i secondi di silenzio del riconoscimento. Se la frase è chiaramente a metà («chiamami
 * domani… alle tre») si aspetta di più. (Le stesse regole della pagina: telefono.js, pausaFrase.)
 */
object FineFrase {
    private val sospesa = Regex(
        "(?:^|\\s)(?:e|ed|o|oppure|ma|però|che|di|del|dello|della|dei|delle|a|al|allo|alla|ai|alle|da|dal|dalla|in|nel|nella|" +
            "con|per|su|sul|sulla|tra|fra|il|lo|la|i|gli|le|un|uno|una|se|quando|poi|anche|cioè|tipo|mi|ti)$", RegexOption.IGNORE_CASE)
    // «chiamami domani», «ricordami il dentista»: di solito segue l'ora
    private val vuoleOra = Regex("^\\s*(?:morgana[\\s,]+)?(?:ricordami|chiamami|svegliami)\\b", RegexOption.IGNORE_CASE)
    private val conOra = Regex("\\d|\\b(?:ora|ore|mezz\\w*|mezzogiorno|mezzanotte|quando|appena|adesso|subito)\\b", RegexOption.IGNORE_CASE)

    fun aMeta(testo: String): Boolean {
        val t = testo.trim()
        return sospesa.containsMatchIn(t) || (vuoleOra.containsMatchIn(t) && !conOra.containsMatchIn(t))
    }

    /** Millisecondi senza parole nuove dopo i quali la frase è finita. */
    fun pausa(testo: String): Long = if (aMeta(testo)) 2_700L else 1_500L

    /** Si sente ancora parlare (le parole scritte possono arrivare in ritardo, con la rete lenta)? Al massimo per 4 secondi. */
    fun parlaAncora(daUltimaVoce: Long, daUltimaParola: Long): Boolean = daUltimaVoce < 600 && daUltimaParola < 4_000
}
