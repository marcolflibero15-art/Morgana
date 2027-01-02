package it.morgana.app

import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

/**
 * L'app si aggiorna da sola.
 *
 * Il PC dice che c'è una versione nuova → l'app la scarica dal PC, CONTROLLA che sia proprio Morgana (stesso nome e
 * stessa firma digitale di quella installata, versione più alta) e la installa sopra: dati e collegamento restano.
 * Da Android 12 senza chiedere niente; prima con un tocco su «Aggiorna». Serve il permesso «Installa app sconosciute»
 * per Morgana (una volta sola).
 *
 * Se il controllo di Android (Play Protect) non lascia passare l'aggiornamento fatto in silenzio (succede con le app
 * che non vengono dal Play Store: «INSTALL_FAILED_VERIFICATION_FAILURE»), lo stesso file passa al programma di
 * installazione di Android, dove l'utente vede «Aggiorna» e, se compare l'avviso, «Installa comunque». Da lì in poi
 * gli aggiornamenti si fanno sempre così.
 *
 * La versione per gli amici non ha un PC: guarda l'ultima versione pubblicata sul progetto GitHub di Morgana (app.json:
 * versione, impronta e dimensione del file). Se l'utente ha detto sì agli aggiornamenti automatici la scarica e la
 * installa da sola, con gli stessi controlli; se no chiede (app aperta) o lascia una notifica «tocca per aggiornare».
 */
object Aggiornamento {
    @Volatile private var inCorso = false
    private const val OGNI_QUANTO = 6 * 3600_000L  // la versione per gli amici controlla al massimo ogni 6 ore

    fun controlla(c: Context, versione: Int) {
        if (versione <= BuildConfig.VERSION_CODE || inCorso) return
        inCorso = true
        Thread {
            try {
                aggiorna(c.applicationContext, versione)
            } catch (e: Exception) {
                MorganaApp.annota(c, "AGGIORNAMENTO non riuscito: ${e.message?.take(200)}")
                // senza Tailscale il file non si scarica da qui: lo porta la pagina dal ponte, appena apri l'app
                if (Impostazioni.ponte(c) != null) avvisa(c, "C'è la versione 1.$versione di Morgana",
                    "Apri Morgana: si aggiorna da sola.", Impostazioni.firmato(c, Intent(c, Principale::class.java)))
            } finally {
                inCorso = false
            }
        }.start()
    }

    /** Chiede al PC qual è l'ultima versione (all'apertura dell'app). Da chiamare fuori dal filo principale. */
    fun chiediVersione(c: Context) {
        val server = Impostazioni.server(c).ifBlank { return }
        try {
            val r = OkHttpClient.Builder().callTimeout(15, TimeUnit.SECONDS).build()
                .newCall(Request.Builder().url("$server/app/versione").build()).execute()
            val j = org.json.JSONObject(r.body?.string() ?: "{}")
            val v = j.optInt("versione", 0)
            Impostazioni.impostaLinkAmici(c, j.optString("link_amici", ""))
            Condividi.preparaAmici(c, j.optInt("versione_amici", v))
            controlla(c, v)
        } catch (e: Exception) {
            // PC spento: si riprova alla prossima apertura
        }
    }

    /**
     * ☰ → 🔄 Aggiorna Morgana: controlla adesso e racconta alla pagina come va (`esito`: fase, versione, testo). Senza il
     * permesso «Installa app sconosciute» apre la sua schermata: lì il sì lo dà l'utente.
     */
    fun adesso(c: Context, esito: (String, Int, String) -> Unit) {
        val server = Impostazioni.server(c)
        if (server.isBlank()) return esito("niente_pc", 0, "")
        if (inCorso) return esito("scarico", 0, "")
        inCorso = true
        val app = c.applicationContext
        Thread {
            var versione = 0
            try {
                versione = OkHttpClient.Builder().callTimeout(15, TimeUnit.SECONDS).build()
                    .newCall(Request.Builder().url("$server/app/versione").build()).execute()
                    .use { r -> org.json.JSONObject(r.body?.string() ?: "{}").optInt("versione", 0) }
                when {
                    versione <= BuildConfig.VERSION_CODE -> esito("ultima", versione, "")
                    !app.packageManager.canRequestPackageInstalls() -> {
                        esito("permesso", versione, "")
                        c.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:${c.packageName}")))
                    }
                    else -> {
                        esito("scarico", versione, "")
                        aggiorna(app, versione)
                        esito("installo", versione, "")
                    }
                }
            } catch (e: SecurityException) {
                MorganaApp.annota(app, "AGGIORNAMENTO rifiutato: ${e.message?.take(200)}")
                esito("errore", versione, "il file scaricato non è quello giusto")
            } catch (e: Exception) {
                MorganaApp.annota(app, "AGGIORNAMENTO non riuscito: ${e.message?.take(200)}")
                esito("niente_pc", versione, "")
            } finally {
                inCorso = false
            }
        }.start()
    }

    private fun aggiorna(c: Context, versione: Int) {
        if (BuildConfig.AMICI) { // la versione per gli amici non installa da sola: una notifica, e la scarica il browser
            val link = Impostazioni.linkAmici(c).takeIf { !it.endsWith("/installa") } ?: (Impostazioni.server(c) + "/app/MorganaAmici.apk")
            avvisa(c, "C'è una versione nuova di Morgana", "Tocca qui per scaricarla, poi aprila e premi «Aggiorna».",
                Intent(Intent.ACTION_VIEW, android.net.Uri.parse(link)))
            return
        }
        if (!c.packageManager.canRequestPackageInstalls()) {
            avvisa(c, "C'è la versione 1.$versione di Morgana", "Per aggiornarmi da sola tocca qui e permetti «Installa app sconosciute» a Morgana.",
                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:${c.packageName}")))
            return
        }
        val file = File(c.cacheDir, Condividi.AGGIORNAMENTO)
        val r = OkHttpClient.Builder().callTimeout(5, TimeUnit.MINUTES).build()
            .newCall(Request.Builder().url(Impostazioni.server(c) + "/app/Morgana.apk").build()).execute()
        if (!r.isSuccessful) throw IllegalStateException("download ${r.code}")
        r.body!!.byteStream().use { dentro -> file.outputStream().use { dentro.copyTo(it) } }
        val motivo = nonValido(c, file)
        if (motivo != null) {
            file.delete()
            throw SecurityException("file rifiutato: $motivo")
        }
        if (Impostazioni.aggiornaAMano(c)) installaAMano(c, versione) else installa(c, file)
    }

    /**
     * L'aggiornamento arrivato dalla pagina, scaricato dal PC attraverso il ponte (senza Tailscale il servizio non lo
     * può scaricare da sé). Stessi controlli: deve essere Morgana, più nuova, con la stessa firma.
     */
    fun daPagina(c: Context, base64: String) {
        if (BuildConfig.AMICI || inCorso) return
        inCorso = true
        Thread {
            try {
                if (!c.packageManager.canRequestPackageInstalls()) {
                    avvisa(c, "C'è una versione nuova di Morgana", "Per aggiornarmi da sola tocca qui e permetti «Installa app sconosciute» a Morgana.",
                        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:${c.packageName}")))
                    return@Thread
                }
                val file = File(c.cacheDir, Condividi.AGGIORNAMENTO)
                file.writeBytes(java.util.Base64.getDecoder().decode(base64))
                val motivo = nonValido(c, file)
                if (motivo != null) {
                    file.delete()
                    MorganaApp.annota(c, "AGGIORNAMENTO dal ponte rifiutato: $motivo")
                    return@Thread
                }
                if (Impostazioni.aggiornaAMano(c)) installaAMano(c) else installa(c.applicationContext, file)
            } catch (e: Exception) {
                MorganaApp.annota(c, "AGGIORNAMENTO dal ponte non riuscito: ${e.message?.take(200)}")
            } finally {
                inCorso = false
            }
        }.start()
    }

    // --- La versione per gli amici: gli aggiornamenti pubblicati su GitHub ----------------------------------------
    /** Dove si trova l'ultima versione pubblicata ("" se questa app non lo sa: allora niente aggiornamenti da GitHub). */
    fun github(): String = BuildConfig.GITHUB.takeIf { Regex("\\d{1,15}|[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}").matches(it) } ?: ""

    /**
     * La richiesta per un file dell'ultima versione pubblicata (null: non ancora pubblicato). Il progetto si indica con il suo
     * numero, che vale anche se cambia nome (allora il file si cerca nella scheda dell'ultima versione), o con «utente/progetto».
     */
    private fun richiesta(http: OkHttpClient, nome: String): Request? {
        val dove = github()
        if (!dove.all { it.isDigit() }) return Request.Builder().url("https://github.com/$dove/releases/latest/download/$nome").build()
        val scheda = http.newCall(Request.Builder().url("https://api.github.com/repositories/$dove/releases/latest")
            .header("Accept", "application/vnd.github+json").build()).execute().use { r ->
            if (r.code == 404) return null // non ancora pubblicata
            if (!r.isSuccessful) throw IllegalStateException("risposta ${r.code}")
            r.body?.string()?.take(500_000) ?: "{}"
        }
        return indirizzoFile(scheda, nome)?.let { Request.Builder().url(it).header("Accept", "application/octet-stream").build() }
    }

    /** Dove si scarica quel file, dalla scheda di una versione (null se non c'è). */
    fun indirizzoFile(scheda: String, nome: String): String? {
        val file = org.json.JSONObject(scheda).optJSONArray("assets") ?: return null
        for (i in 0 until file.length()) {
            val f = file.optJSONObject(i) ?: continue
            if (f.optString("name") == nome) return f.optString("url").takeIf { it.startsWith("https://api.github.com/repos") }
        }
        return null
    }

    class Nuova(val versione: Int, val note: String, val sha256: String, val dimensione: Long)

    /** La scheda dell'ultima versione pubblicata, se è più nuova di questa (null se no). */
    private fun cercaNuova(): Nuova? {
        if (github().isBlank()) return null
        val http = OkHttpClient.Builder().callTimeout(20, TimeUnit.SECONDS).build()
        val j = http.newCall(richiesta(http, "app.json") ?: return null).execute().use { r ->
                if (r.code == 404) return null // non ancora pubblicata
                if (!r.isSuccessful) throw IllegalStateException("risposta ${r.code}")
                org.json.JSONObject(r.body?.string()?.take(16000) ?: "{}")
            }
        val v = j.optInt("versione", 0)
        if (v <= BuildConfig.VERSION_CODE) return null
        return Nuova(v, j.optString("note", "").trim().take(600), j.optString("sha256", "").lowercase(),
            j.optLong("dimensione", 0))
    }

    /**
     * All'apertura dell'app (al massimo ogni 6 ore) o dal menu ☰ → Aggiornamenti: c'è una versione nuova? Con il sì
     * dell'utente si installa da sola; se no `chiedi` (l'app è aperta) o una notifica. `esito`: un messaggio breve da
     * mostrare quando il controllo l'ha chiesto l'utente («hai già l'ultima»).
     */
    fun controllaAmici(c: Context, chiedi: ((Nuova) -> Unit)?, forza: Boolean = false, esito: ((String) -> Unit)? = null) {
        if (!BuildConfig.AMICI || github().isBlank() || inCorso) return
        if (!forza && System.currentTimeMillis() - Impostazioni.ultimoControllo(c) < OGNI_QUANTO) return
        inCorso = true
        val app = c.applicationContext
        Thread {
            try {
                Impostazioni.impostaUltimoControllo(app, System.currentTimeMillis())
                val nuova = cercaNuova()
                when {
                    nuova == null -> esito?.invoke("Hai già l'ultima versione di Morgana (${BuildConfig.VERSION_NAME}).")
                    Impostazioni.consensoAggiornamenti(app) == "si" -> {
                        esito?.invoke("Scarico la versione 1.${nuova.versione}…")
                        scaricaEInstalla(app, nuova)
                    }
                    chiedi != null && Principale.visibile -> chiedi(nuova)
                    else -> avvisa(app, "C'è la versione 1.${nuova.versione} di Morgana",
                        (if (nuova.note.isNotBlank()) nuova.note + "\n" else "") + "Tocca qui per aggiornarla.",
                        Impostazioni.firmato(app, Intent(app, Principale::class.java).putExtra("aggiorna_app", true)))
                }
            } catch (e: Exception) {
                MorganaApp.annota(app, "AGGIORNAMENTO (GitHub) non riuscito: ${e.message?.take(200)}")
                esito?.invoke("Non riesco a controllare gli aggiornamenti: c'è internet?")
            } finally {
                inCorso = false
            }
        }.start()
    }

    /** «Aggiorna» toccato (nella domanda o nella notifica): scarica e installa adesso. */
    fun aggiornaAmici(c: Context) {
        if (!BuildConfig.AMICI || inCorso) return
        inCorso = true
        val app = c.applicationContext
        Thread {
            try {
                val nuova = cercaNuova()
                if (nuova != null) scaricaEInstalla(app, nuova)
            } catch (e: Exception) {
                MorganaApp.annota(app, "AGGIORNAMENTO (GitHub) non riuscito: ${e.message?.take(200)}")
                avvisa(app, "Aggiornamento di Morgana non riuscito", "Controlla internet e riprova dal menu ☰ → 🔄 Aggiorna Morgana.", null)
            } finally {
                inCorso = false
            }
        }.start()
    }

    private fun scaricaEInstalla(c: Context, nuova: Nuova) {
        if (!c.packageManager.canRequestPackageInstalls()) {
            avvisa(c, "C'è la versione 1.${nuova.versione} di Morgana",
                "Per aggiornarmi tocca qui e permetti «Installa app sconosciute» a Morgana (una volta sola), poi riaprimi.",
                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:${c.packageName}")))
            return
        }
        val file = File(c.cacheDir, Condividi.AGGIORNAMENTO)
        val http = OkHttpClient.Builder().callTimeout(10, TimeUnit.MINUTES).build()
        http.newCall(richiesta(http, "MorganaAmici.apk") ?: throw IllegalStateException("il file non c'è")).execute().use { r ->
                if (!r.isSuccessful) throw IllegalStateException("download ${r.code}")
                r.body!!.byteStream().use { dentro -> file.outputStream().use { dentro.copyTo(it) } }
            }
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { dentro ->
            val pezzo = ByteArray(64 * 1024)
            while (true) {
                val letti = dentro.read(pezzo)
                if (letti < 0) break
                digest.update(pezzo, 0, letti)
            }
        }
        val impronta = digest.digest().joinToString("") { "%02x".format(it) }
        if ((nuova.dimensione > 0 && file.length() != nuova.dimensione) || (nuova.sha256.isNotBlank() && impronta != nuova.sha256)) {
            file.delete()
            throw SecurityException("il file scaricato non è quello pubblicato")
        }
        val motivo = nonValido(c, file)
        if (motivo != null) {
            file.delete()
            throw SecurityException("file rifiutato: $motivo")
        }
        MorganaApp.annota(c, "AGGIORNAMENTO 1.${nuova.versione} scaricato dal progetto GitHub: lo installo")
        if (Impostazioni.aggiornaAMano(c)) installaAMano(c, nuova.versione) else installa(c, file)
    }

    /** Il programma di installazione di Android, con il suo «Aggiorna» (e l'eventuale «Installa comunque»). */
    fun installaAMano(c: Context, versione: Int = 0) {
        val intent = Intent(Intent.ACTION_VIEW)
            .setDataAndType(Condividi.uriAggiornamento(c), "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        val nuova = if (versione > 0) "la versione 1.$versione di Morgana" else "la versione nuova di Morgana"
        if (Principale.visibile) {
            try { c.startActivity(intent); return } catch (e: Exception) { /* sotto: con la notifica */ }
        }
        avvisa(c, "C'è $nuova", "Tocca qui e premi «Aggiorna». Se Android avvisa «App sconosciuta», tocca «Altri dettagli» → «Installa comunque».", intent)
    }

    /** null se il file è davvero una versione più nuova di Morgana firmata con la stessa chiave; se no il perché. */
    fun nonValido(c: Context, file: File): String? {
        val pm = c.packageManager
        val nuova = archivio(pm, file) ?: return "non è un'app"
        if (nuova.packageName != c.packageName) return "è un'altra app (${nuova.packageName})"
        if (versione(nuova) <= BuildConfig.VERSION_CODE) return "non è più nuova"
        val mia = installata(pm, c.packageName)
        val firmeNuove = firme(nuova)
        if (firmeNuove.isEmpty() || firmeNuove != firme(mia)) return "firma diversa"
        return null
    }

    @Suppress("DEPRECATION")
    private fun archivio(pm: PackageManager, file: File): PackageInfo? =
        if (Build.VERSION.SDK_INT >= 28) pm.getPackageArchiveInfo(file.path, PackageManager.GET_SIGNING_CERTIFICATES)
        else pm.getPackageArchiveInfo(file.path, PackageManager.GET_SIGNATURES)

    @Suppress("DEPRECATION")
    private fun installata(pm: PackageManager, nome: String): PackageInfo =
        if (Build.VERSION.SDK_INT >= 28) pm.getPackageInfo(nome, PackageManager.GET_SIGNING_CERTIFICATES)
        else pm.getPackageInfo(nome, PackageManager.GET_SIGNATURES)

    @Suppress("DEPRECATION")
    private fun versione(p: PackageInfo): Long = if (Build.VERSION.SDK_INT >= 28) p.longVersionCode else p.versionCode.toLong()

    @Suppress("DEPRECATION")
    private fun firme(p: PackageInfo): Set<String> {
        val grezze = if (Build.VERSION.SDK_INT >= 28) p.signingInfo?.apkContentsSigners else p.signatures
        return grezze.orEmpty().map { s ->
            MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).joinToString("") { "%02x".format(it) }
        }.toSet()
    }

    private fun installa(c: Context, file: File) {
        val installatore = c.packageManager.packageInstaller
        val parametri = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        parametri.setAppPackageName(c.packageName)
        if (Build.VERSION.SDK_INT >= 31) parametri.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        val id = installatore.createSession(parametri)
        installatore.openSession(id).use { sessione ->
            sessione.openWrite("morgana", 0, file.length()).use { fuori ->
                file.inputStream().use { it.copyTo(fuori) }
                sessione.fsync(fuori)
            }
            val esito = PendingIntent.getBroadcast(c, 90, Intent(c, EsitoAggiornamento::class.java),
                PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            sessione.commit(esito.intentSender)
        }
    }

    fun avvisa(c: Context, titolo: String, testo: String, intent: Intent?) {
        Servizio.canali(c)
        val b = Notification.Builder(c, Servizio.CANALE_AVVISI)
            .setSmallIcon(android.R.drawable.stat_sys_download_done)
            .setContentTitle(titolo)
            .setContentText(testo)
            .setStyle(Notification.BigTextStyle().bigText(testo))
            .setAutoCancel(true)
        if (intent != null) {
            b.setContentIntent(PendingIntent.getActivity(c, 91, intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
        }
        (c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(92, b.build())
    }
}

/** Com'è andata l'installazione: se Android vuole un tocco di conferma, lo chiede (subito o con una notifica). */
class EsitoAggiornamento : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        when (i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                val conferma: Intent? = if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                else @Suppress("DEPRECATION") i.getParcelableExtra(Intent.EXTRA_INTENT)
                conferma ?: return
                if (Principale.visibile || Settings.canDrawOverlays(c)) {
                    c.startActivity(conferma.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                } else {
                    Aggiornamento.avvisa(c, "Morgana è pronta ad aggiornarsi", "Tocca qui e poi «Aggiorna».", conferma)
                }
            }
            PackageInstaller.STATUS_SUCCESS -> Unit // l'app riparte da sola (Avvio: «aggiornata»)
            PackageInstaller.STATUS_FAILURE_ABORTED -> Unit // l'utente ha detto «Annulla»: si riprova la prossima volta
            else -> {
                val perche = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE).orEmpty()
                MorganaApp.annota(c, "AGGIORNAMENTO fallito: $perche (si passa al tocco su «Installa»)")
                // Android non lascia aggiornare in silenzio: lo stesso file, con il suo programma di installazione
                Impostazioni.impostaAggiornaAMano(c, true)
                Aggiornamento.installaAMano(c)
            }
        }
    }
}
