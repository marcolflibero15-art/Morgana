package it.morgana.app

import java.text.Normalizer

/** Piccole regole sul testo, senza Android: si provano sul PC (test in src/test). */
object Testo {
    /** «WhatsApp Business» → «whatsapp business»; «Città» → «citta». */
    fun semplice(s: String): String =
        Normalizer.normalize(s.lowercase(), Normalizer.Form.NFD)
            .replace(Regex("\\p{M}+"), "")
            .replace(Regex("[^a-z0-9 ]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()

    /** «l'app di Revolut», «applicazione Revolut» → «revolut» (il nome dell'app e basta). */
    fun nomeApp(s: String): String = semplice(s)
        .replace(Regex("^(?:(?:l|la|il|lo|le|gli|i|mi|per favore|dai)\\s+)*(?:app(?:licazione)?\\s+)?(?:(?:di|del|della|dello|dei)\\s+)?"), "")
        .trim()

    /** Quanto un nome (app o contatto) somiglia a quello chiesto: 0 = per niente, 4 = uguale. Anche detto male dalla
     *  voce («rivolut» = Revolut, «whats app» = WhatsApp): qualche lettera diversa va bene, se il nome è lungo. */
    fun somiglianza(nome: String, cercato: String): Int {
        val n = semplice(nome)
        val c = semplice(cercato)
        if (n.isEmpty() || c.isEmpty()) return 0
        val nc = n.replace(" ", "")
        val cc = c.replace(" ", "")
        return when {
            n == c || nc == cc -> 4
            cc.length >= 3 && (n.startsWith("$c ") || n.startsWith(c) || nc.startsWith(cc)) -> 3
            n.split(" ").any { it == c } -> 2
            c.length >= 4 && (n.contains(c) || nc.contains(cc)) -> 1
            cc.length >= 5 && (vicino(nc, cc) || n.split(" ").any { it.length >= 4 && vicino(it, cc) }) -> 1
            else -> 0
        }
    }

    /** Due parole quasi uguali: al massimo una lettera su cinque diversa. */
    fun vicino(a: String, b: String): Boolean = distanza(a, b) <= maxOf(1, minOf(a.length, b.length) / 5)

    fun distanza(a: String, b: String): Int {
        var prima = IntArray(b.length + 1) { it }
        for (i in 1..a.length) {
            val ora = IntArray(b.length + 1)
            ora[0] = i
            for (j in 1..b.length) {
                ora[j] = minOf(prima[j] + 1, ora[j - 1] + 1, prima[j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1)
            }
            prima = ora
        }
        return prima[b.length]
    }

    /** «7», «7:30», «07.30», «7 e 30», «7 e mezza», «19 e un quarto» → (ore, minuti). */
    fun ora(s: String): Pair<Int, Int>? {
        val t = semplice(s.replace(":", " ").replace(".", " "))
        val m = Regex("^(?:alle |le )?(\\d{1,2})(?: e)?(?: (\\d{1,2}|mezza|un quarto|tre quarti))?$").find(t) ?: return null
        val ore = m.groupValues[1].toInt()
        val minuti = when (val x = m.groupValues[2]) {
            "" -> 0
            "mezza" -> 30
            "un quarto" -> 15
            "tre quarti" -> 45
            else -> x.toInt()
        }
        return if (ore in 0..23 && minuti in 0..59) ore to minuti else null
    }

    /** Il tipo di messaggio dall'app che ha mandato la notifica (null = non è un messaggio). */
    fun tipoMessaggio(pacchetto: String): String? = when (pacchetto) {
        "com.whatsapp", "com.whatsapp.w4b" -> "whatsapp"
        "org.telegram.messenger", "org.telegram.plus", "org.thunderdog.challegram" -> "telegram"
        "com.google.android.apps.messaging", "com.samsung.android.messaging", "com.android.mms",
        "com.android.messaging", "com.oneplus.mms", "com.miui.mms" -> "sms"
        "com.google.android.gm", "com.microsoft.office.outlook", "com.yahoo.mobile.client.android.mail",
        "it.libero.mail", "com.samsung.android.email.provider" -> "email"
        "com.instagram.android" -> "instagram"
        "com.facebook.orca" -> "messenger"
        "com.discord" -> "discord"
        else -> null
    }

    /** I riassunti («3 nuovi messaggi», «WhatsApp») non sono messaggi di qualcuno. */
    fun eRiassunto(titolo: String, testo: String): Boolean {
        val t = semplice(titolo)
        val x = semplice(testo)
        return t.isEmpty() || t in setOf("whatsapp", "telegram", "messaggi", "gmail", "whatsapp business") ||
            Regex("^\\d+ (nuovi )?messaggi").containsMatchIn(x) || Regex("^\\d+ (new )?messages").containsMatchIn(x) ||
            x.contains("controllo dei nuovi messaggi") || x.contains("checking for new messages")
    }
}
