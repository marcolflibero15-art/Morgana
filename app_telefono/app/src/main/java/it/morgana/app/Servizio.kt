package it.morgana.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.RingtoneManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.provider.Settings
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Il servizio sempre acceso: resta collegato al PC anche ad app chiusa (e riparte da solo dopo il riavvio).
 * Dal PC arrivano i comandi («metti la sveglia», «trova il telefono»), le chiamate di Morgana e gli avvisi; verso il PC
 * vanno gli esiti dei comandi.
 */
class Servizio : Service() {

    companion object {
        const val CANALE_SERVIZIO = "servizio"
        const val CANALE_AVVISI = "avvisi"
        const val CANALE_CHIAMATE = "chiamate_morgana"
        const val CANALE_ASSISTENTE = "assistente"
        const val DOPPIO_TOCCO_MS = 900L
        private const val ID_FISSA = 1
        const val ID_CHIAMATA = 2  // la notifica «Morgana ti chiama» (dal PC)
        @Volatile private var istanza: Servizio? = null
        @Volatile var connesso = false
        private val coda = ArrayDeque<String>()

        fun avvia(c: Context) {
            c.startForegroundService(Intent(c, Servizio::class.java))
        }

        /** Manda al PC (o tiene da parte finché il PC non torna: al massimo 50). */
        fun invia(j: JSONObject) {
            val t = j.toString()
            if (istanza?.ws?.send(t) == true) return
            // senza Tailscale: dal ponte (ntfy, cifrato)
            val cfg = if (istanza?.viaNtfy == true) istanza?.let { PonteNtfy.config(it) } else null
            if (cfg != null) {
                Thread { if (!PonteNtfy.pubblica(cfg, JSONObject().put("t", "app").put("d", j))) synchronized(coda) { coda.addLast(t) } }.start()
                return
            }
            synchronized(coda) {
                coda.addLast(t)
                while (coda.size > 50) coda.removeFirst()
            }
        }

        /** Suona la sveglia del collegamento (Ritorno): se il PC non c'è si riprova subito, se c'è si controlla che sia vivo. */
        fun controlla(c: Context) {
            val s = istanza
            if (s != null) {
                s.h.post { s.controllaCollegamento() }
                return
            }
            try {
                avvia(c)
            } catch (e: Exception) {
                // Android non lo lascia partire da chiuso: riparte aprendo l'app
            }
        }

        fun canali(c: Context) {
            val nm = c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.createNotificationChannel(NotificationChannel(CANALE_SERVIZIO, "Collegamento al PC", NotificationManager.IMPORTANCE_MIN))
            nm.createNotificationChannel(NotificationChannel(CANALE_AVVISI, "Avvisi di Morgana", NotificationManager.IMPORTANCE_HIGH))
            val chiamate = NotificationChannel(CANALE_CHIAMATE, "Chiamate di Morgana", NotificationManager.IMPORTANCE_HIGH)
            chiamate.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE),
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).build())
            chiamate.enableVibration(true)
            chiamate.vibrationPattern = longArrayOf(0, 800, 600, 800, 600, 800)
            nm.createNotificationChannel(chiamate)
            val assistente = NotificationChannel(CANALE_ASSISTENTE, "Morgana ti ascolta", NotificationManager.IMPORTANCE_HIGH)
            assistente.setSound(null, null)
            nm.createNotificationChannel(assistente)
        }
    }

    private val client = OkHttpClient.Builder().pingInterval(25, TimeUnit.SECONDS).readTimeout(0, TimeUnit.MILLISECONDS).build()
    @Volatile var ws: WebSocket? = null
    private val h = Handler(Looper.getMainLooper())
    private var attesa = 2_000L
    private var fermo = false
    private val riprova = Runnable { if (!fermo && ws == null) collega() }
    // il collegamento senza Tailscale: in ascolto del proprio canale ntfy (vedi PonteNtfy)
    @Volatile var viaNtfy = false
    @Volatile private var ascoltoNtfy: okhttp3.Call? = null
    @Volatile private var filoNtfy: Thread? = null
    private var ultimoInfoNtfy = 0L

    // --- Due tocchi del tasto di accensione → Morgana ascolta -----------------------------------
    // Android non fa leggere il tasto alle app: però ogni tocco spegne o accende lo schermo. Due cambi in meno di un
    // secondo = doppio tocco. Mai durante una telefonata (il sensore di vicinanza accende e spegne lo schermo).
    private val doppio = DoppioTocco(DOPPIO_TOCCO_MS)
    private val schermo = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            if (i.action == Intent.ACTION_SCREEN_ON && ws == null) controllaCollegamento()
            val am = getSystemService(Context.AUDIO_SERVICE) as AudioManager
            val inChiamata = am.mode == AudioManager.MODE_IN_CALL || am.mode == AudioManager.MODE_IN_COMMUNICATION ||
                am.mode == AudioManager.MODE_RINGTONE
            if (doppio.cambio(SystemClock.elapsedRealtime(), inChiamata, Impostazioni.doppioTasto(c))) apriAssistente()
        }
    }

    private fun apriAssistente() {
        // la versione piccola: compare in basso sopra quello che stavi facendo, ascolta, risponde e riascolta
        val intent = Impostazioni.firmato(this, Intent(this, Piccola::class.java).putExtra("ascolta", true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        (getSystemService(Context.VIBRATOR_SERVICE) as Vibrator).vibrate(VibrationEffect.createOneShot(60, VibrationEffect.DEFAULT_AMPLITUDE))
        if (Settings.canDrawOverlays(this)) {
            startActivity(intent) // con «aprire le app da sola» parte subito, anche sopra la schermata di blocco
            return
        }
        // senza quel permesso: una notifica «a schermo intero» (con lo schermo bloccato si apre da sola)
        val pi = PendingIntent.getActivity(this, 77, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = Notification.Builder(this, CANALE_ASSISTENTE)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle("Morgana")
            .setContentText("Tocca e parla")
            .setCategory(Notification.CATEGORY_CALL)
            .setFullScreenIntent(pi, true)
            .setContentIntent(pi)
            .setAutoCancel(true)
            .setTimeoutAfter(15_000)
            .build()
        (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(3, n)
    }

    override fun onCreate() {
        super.onCreate()
        istanza = this
        canali(this)
        val n = notificaFissa("Mi collego al PC…")
        if (Build.VERSION.SDK_INT >= 34) startForeground(ID_FISSA, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        else startForeground(ID_FISSA, n)
        val filtro = IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_SCREEN_ON)
        }
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(schermo, filtro, Context.RECEIVER_NOT_EXPORTED)
        else registerReceiver(schermo, filtro)
        val filtroBatteria = IntentFilter(Intent.ACTION_BATTERY_LOW)
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(batteria, filtroBatteria, Context.RECEIVER_NOT_EXPORTED)
        else registerReceiver(batteria, filtroBatteria)
        val filtroAuto = IntentFilter().apply {
            addAction(android.bluetooth.BluetoothDevice.ACTION_ACL_CONNECTED)
            addAction(android.bluetooth.BluetoothDevice.ACTION_ACL_DISCONNECTED)
        }
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(auto, filtroAuto, Context.RECEIVER_NOT_EXPORTED)
        else registerReceiver(auto, filtroAuto)
        Luoghi.registra(this)
        osservaCalendario()
        Ritorno.metti(this)
        collega()
    }

    // --- Il calendario del telefono al PC: all'avvio del collegamento, quando cambia, e ogni 2 ore ----------------------
    private var osservato = false
    private val mandaCalendario = Runnable { mandaCalendarioOra() }
    private val osservatore = object : android.database.ContentObserver(h) {
        override fun onChange(selfChange: Boolean) {
            h.removeCallbacks(mandaCalendario)
            h.postDelayed(mandaCalendario, 30_000) // più modifiche di fila: una volta sola
        }
    }

    private fun osservaCalendario() {
        if (osservato || !Calendario.permesso(this)) return
        try {
            contentResolver.registerContentObserver(android.provider.CalendarContract.Events.CONTENT_URI, true, osservatore)
            osservato = true
        } catch (e: SecurityException) {
            // permesso tolto nel frattempo
        }
    }

    private fun mandaCalendarioOra() {
        h.removeCallbacks(mandaCalendario)
        h.postDelayed(mandaCalendario, 2 * 3_600_000L)
        if (!Calendario.permesso(this)) return
        osservaCalendario()
        Thread {
            try {
                Widget.aggiorna(this) // il prossimo appuntamento sul widget della Home
                invia(JSONObject().put("tipo", "calendario").put("eventi", Calendario.eventi(this, 7)))
            } catch (e: Exception) {
                // calendario non leggibile: si riprova tra 2 ore
            }
        }.start()
    }

    // --- L'auto (Bluetooth): salendo, modalità guida; scendendo, il parcheggio segnato da solo -----------------------
    private val auto = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val dispositivo: android.bluetooth.BluetoothDevice? = if (Build.VERSION.SDK_INT >= 33)
                i.getParcelableExtra(android.bluetooth.BluetoothDevice.EXTRA_DEVICE, android.bluetooth.BluetoothDevice::class.java)
            else @Suppress("DEPRECATION") i.getParcelableExtra(android.bluetooth.BluetoothDevice.EXTRA_DEVICE)
            val (classe, nome) = try {
                (dispositivo?.bluetoothClass?.deviceClass ?: return) to (dispositivo.name ?: "auto")
            } catch (e: SecurityException) {
                return // senza il permesso «Dispositivi vicini» non si sa se è l'auto
            }
            val eAuto = classe == android.bluetooth.BluetoothClass.Device.AUDIO_VIDEO_CAR_AUDIO ||
                classe == android.bluetooth.BluetoothClass.Device.AUDIO_VIDEO_HANDSFREE
            if (!eAuto || !Impostazioni.auto(c)) return
            if (i.action == android.bluetooth.BluetoothDevice.ACTION_ACL_CONNECTED) {
                invia(JSONObject().put("tipo", "auto").put("collegata", true).put("nome", nome.take(40)))
                return
            }
            invia(JSONObject().put("tipo", "auto").put("collegata", false).put("nome", nome.take(40)))
            Thread {
                val r = Azioni.esegui(c, JSONObject().put("azione", "parcheggio").put("stato", "salva"))
                if (r.optBoolean("ok")) {
                    (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(77, Notification.Builder(c, CANALE_AVVISI)
                        .setSmallIcon(android.R.drawable.ic_menu_mylocation)
                        .setContentTitle("🅿️ Parcheggio segnato")
                        .setContentText(r.optString("testo"))
                        .setContentIntent(apriApp())
                        .setAutoCancel(true)
                        .build())
                }
            }.start()
        }
    }

    // il telefono quasi scarico: se l'utente è al PC, Morgana glielo dice (una volta ogni ora al massimo)
    private var ultimaBatteria = 0L
    private val batteria = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val adesso = SystemClock.elapsedRealtime()
            if (adesso - ultimaBatteria < 3_600_000L) return
            ultimaBatteria = adesso
            val livello = (getSystemService(Context.BATTERY_SERVICE) as android.os.BatteryManager)
                .getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY)
            invia(JSONObject().put("tipo", "batteria_bassa").put("livello", livello))
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (ws == null) {
            h.removeCallbacks(riprova)
            attesa = 2_000L
            collega()
        }
        return START_STICKY
    }

    override fun onDestroy() {
        fermo = true
        if (osservato) contentResolver.unregisterContentObserver(osservatore)
        h.removeCallbacks(mandaCalendario)
        for (r in listOf(schermo, batteria, auto)) {
            try {
                unregisterReceiver(r)
            } catch (e: Exception) {
                // già tolto
            }
        }
        h.removeCallbacks(riprova)
        Ritorno.togli(this)
        ws?.close(1000, "fine")
        ascoltoNtfy?.cancel()
        if (istanza === this) istanza = null
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun apriApp(percorso: String = "/telefono"): PendingIntent =
        PendingIntent.getActivity(this, percorso.hashCode(),
            Impostazioni.firmato(this, Intent(this, Principale::class.java).putExtra("percorso", percorso).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun notificaFissa(testo: String): Notification =
        Notification.Builder(this, CANALE_SERVIZIO)
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("Morgana")
            .setContentText(testo)
            .setContentIntent(apriApp())
            .setOngoing(true)
            .build()

    private fun stato(testo: String) {
        (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(ID_FISSA, notificaFissa(testo))
    }

    /** Il telefono dormiva e i tentativi erano fermi: si ricomincia da capo, senza aspettare. */
    private fun controllaCollegamento() {
        if (fermo) return
        Ritorno.metti(this)
        val c = ws
        if (c == null) {
            h.removeCallbacks(riprova)
            attesa = 2_000L
            collega()
        } else if (connesso) c.send("{}")  // se il collegamento è morto senza dirlo, così viene fuori
    }

    private fun collega() {
        val biscotto = Impostazioni.biscotto(this)
        val server = Impostazioni.server(this)
        if (biscotto == null || server.isBlank()) {
            if (PonteNtfy.config(this) != null) { collegaNtfy(); return }  // collegata solo dal ponte
            stato("Apri Morgana e collega il telefono con il codice del PC")
            h.postDelayed(riprova, 30_000)
            return
        }
        val url = server.replaceFirst("https://", "wss://").replaceFirst("http://", "ws://") + "/ws/app"
        val richiesta = Request.Builder().url(url)
            .header("Cookie", biscotto)
            .header("User-Agent", "MorganaApp/${BuildConfig.VERSION_NAME}")
            .build()
        ws = client.newWebSocket(richiesta, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                connesso = true
                attesa = 2_000L
                ascoltoNtfy?.cancel()  // c'è il collegamento di prima: il ponte non serve
                h.post { stato("Collegata al PC") }
                webSocket.send(JSONObject().put("tipo", "info").put("info", Azioni.esegui(this@Servizio, JSONObject().put("azione", "info"))).toString())
                val vecchi = synchronized(coda) { coda.toList().also { coda.clear() } }
                vecchi.forEach { webSocket.send(it) }
                MorganaApp.prendi(this@Servizio)?.let { webSocket.send(JSONObject().put("tipo", "errori_app").put("testo", it.takeLast(20_000)).toString()) }
                h.post { mandaCalendarioOra() }
            }

            override fun onMessage(webSocket: WebSocket, text: String) = gestisci(text)

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = perso(code)

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = perso(response?.code ?: 0)
        })
    }

    private fun perso(codice: Int) {
        connesso = false
        ws = null
        if (fermo) return
        h.post {
            stato(if (codice == 403 || codice == 4403) "Collega di nuovo il telefono con il codice del PC"
            else "PC non raggiungibile: riprovo da sola")
        }
        h.removeCallbacks(riprova)
        h.postDelayed(riprova, attesa)
        attesa = (attesa * 2).coerceAtMost(60_000L)
        if (PonteNtfy.config(this) != null) collegaNtfy()  // intanto il ponte (fuori casa, o senza Tailscale)
    }

    /**
     * Il collegamento senza Tailscale: ascolta il proprio canale ntfy (i messaggi del PC, cifrati) e gli risponde sul suo.
     * Stessi messaggi del collegamento di prima: comandi, chiamate, avvisi, promemoria. Ogni 3 ore dice al PC che c'è
     * (ogni messaggio conta tra i 250 al giorno di ntfy: niente di più).
     */
    private fun collegaNtfy() {
        if (filoNtfy?.isAlive == true || fermo) return
        filoNtfy = Thread {
            var pausa = 2_000L
            var da = (System.currentTimeMillis() / 1000 - 5).toString()
            while (!fermo && ws == null) {
                val cfg = PonteNtfy.config(this) ?: break
                try {
                    val chiamata = client.newCall(Request.Builder().url("${cfg.ntfy}/${cfg.tel}/json?since=$da").build())
                    ascoltoNtfy = chiamata
                    chiamata.execute().use { r ->
                        if (!r.isSuccessful) throw java.io.IOException("ntfy ${r.code}")
                        viaNtfy = true
                        connesso = true
                        pausa = 2_000L
                        h.post { stato("Collegata al PC (ponte)") }
                        if (System.currentTimeMillis() - ultimoInfoNtfy > 3 * 3_600_000L) {
                            ultimoInfoNtfy = System.currentTimeMillis()
                            PonteNtfy.pubblica(cfg, JSONObject().put("t", "app").put("d", JSONObject().put("tipo", "info")
                                .put("info", Azioni.esegui(this, JSONObject().put("azione", "info")))))
                            val vecchi = synchronized(coda) { coda.toList().takeLast(10).also { coda.clear() } }
                            vecchi.forEach { PonteNtfy.pubblica(cfg, JSONObject().put("t", "app").put("d", JSONObject(it))) }
                        }
                        val sorgente = r.body!!.source()
                        while (!fermo && ws == null) {
                            val riga = sorgente.readUtf8Line() ?: break
                            val m = try { JSONObject(riga) } catch (e: Exception) { continue }
                            if (m.optString("event") != "message") continue
                            da = m.optString("id", da)
                            val testo = m.optJSONObject("attachment")?.optString("url")?.takeIf { it.startsWith(cfg.ntfy) }?.let { u ->
                                client.newCall(Request.Builder().url(u).build()).execute().use { if (it.isSuccessful) it.body?.string() else null }
                            } ?: m.optString("message")
                            val d = PonteNtfy.decifra(cfg.chiave, cfg.tel, testo) ?: continue
                            if (d.optString("t") == "app") d.optJSONObject("d")?.let { gestisci(it.toString()) }
                        }
                    }
                } catch (e: Exception) {
                    // ntfy non raggiungibile (niente rete) o il collegamento di prima è tornato
                } finally {
                    viaNtfy = false
                    if (ws == null) connesso = false
                    ascoltoNtfy = null
                }
                if (fermo || ws != null) break
                try { Thread.sleep(pausa) } catch (e: InterruptedException) { break }
                pausa = (pausa * 2).coerceAtMost(60_000L)
            }
        }.apply { isDaemon = true; start() }
    }

    private fun gestisci(testo: String) {
        val j = try { JSONObject(testo) } catch (e: Exception) { return }
        when (j.optString("tipo")) {
            "comando_telefono" -> {
                val fai = Runnable {
                    val esito = Azioni.esegui(this, j)
                    invia(esito.put("tipo", "esito_telefono").put("id", j.optString("id")))
                }
                // la posizione può volerci qualche secondo: su un filo a parte, il resto sul principale
                if (j.optString("azione") in Principale.LENTE) Thread(fai).start() else h.post(fai)
            }
            // con l'app davanti ci pensa la pagina (schermata della chiamata, avvisi in chat)
            "chiamata" -> if (!Principale.visibile) h.post { mostraChiamata(j) }
            "avviso" -> if (!Principale.visibile) h.post { mostraAvviso(j) }
            "aggiorna" -> Aggiornamento.controlla(this, j.optInt("versione", 0)) // versione nuova sul PC: si aggiorna da sola
            // i promemoria del PC: la sveglia del telefono li suona se all'ora giusta il PC non c'è
            "promemoria" -> Promemoria.daPc(this, j.optJSONArray("lista"))
        }
    }

    private fun mostraChiamata(j: JSONObject) {
        val pi = apriApp(j.optString("url", "/telefono"))
        val n = Notification.Builder(this, Suonerie.canale(this))  // con la suoneria scelta in ⚙️
            .setSmallIcon(android.R.drawable.sym_call_incoming)
            .setContentTitle("📞 Morgana ti chiama")
            .setContentText(j.optString("testo"))
            .setCategory(Notification.CATEGORY_CALL)
            .setFullScreenIntent(pi, true)
            .setContentIntent(pi)
            .setAutoCancel(true)
            .setTimeoutAfter(60_000)
            .addAction(Notification.Action.Builder(null, "Rispondi", pi).build())
            .build()
        n.flags = n.flags or Notification.FLAG_INSISTENT // suona finché non rispondi (al massimo un minuto), come una telefonata
        (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(ID_CHIAMATA, n)
    }

    private fun mostraAvviso(j: JSONObject) {
        val id = j.optString("testo").hashCode()
        val b = Notification.Builder(this, CANALE_AVVISI)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(j.optString("titolo", "Morgana"))
            .setContentText(j.optString("testo"))
            .setStyle(Notification.BigTextStyle().bigText(j.optString("testo")))
            .setContentIntent(apriApp(j.optString("url", "/telefono")))
            .setAutoCancel(true)
        // i pulsanti («Spegni tutto»…): toccandoli, Morgana fa quella richiesta come se l'avessi scritta
        val azioni = j.optJSONArray("azioni")
        for (i in 0 until minOf(azioni?.length() ?: 0, 2)) {
            val a = azioni!!.getJSONObject(i)
            val pi = PendingIntent.getBroadcast(this, id + i, Intent(this, AzioneAvviso::class.java)
                .putExtra("comando", a.optString("comando")).putExtra("notifica", id),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            b.addAction(Notification.Action.Builder(null, a.optString("etichetta"), pi).build())
        }
        (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(id, b.build())
    }
}
