package it.morgana.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import org.json.JSONObject

/**
 * Il guardiano della Plancia, acceso solo se l'utente lo vuole (e gli ha dato «accesso all'utilizzo»):
 * - i video brevi: dopo N minuti di fila su TikTok, Reels, Shorts… Morgana chiama («sono 15 minuti di TikTok: torniamo ai
 *   compiti?»);
 * - la regola del mattino: finché i compiti del mattino non sono fatti, le app non permesse riportano alla Plancia.
 * Guarda solo quale app è davanti (dagli eventi di utilizzo di Android), mai cosa c'è dentro; a schermo spento si ferma.
 */
class Guardiano : Service() {

    companion object {
        private const val CANALE = "guardiano"
        private const val ID = 9

        fun serve(j: JSONObject): Boolean = j.optJSONObject("guardiano")?.optBoolean("attivo") == true ||
            j.optJSONObject("regola")?.optBoolean("attiva") == true

        /** Acceso se serve (e c'è il permesso), spento se no. */
        fun aggiorna(c: Context, j: JSONObject = Plancia.json(c)) {
            val i = Intent(c, Guardiano::class.java)
            if (serve(j) && Plancia.permessoUso(c)) {
                try {
                    c.startForegroundService(i)
                } catch (e: Exception) {
                    // Android non lo lascia partire adesso (in sottofondo): riparte alla prossima apertura dell'app
                }
            } else c.stopService(i)
        }
    }

    private val h = Handler(Looper.getMainLooper())
    private var acceso = false
    private val giro = object : Runnable {
        override fun run() {
            val pausa = try { controlla() } catch (e: Exception) { 20_000L }
            if (acceso) h.postDelayed(this, pausa)
        }
    }
    private val schermo = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            h.removeCallbacks(giro)
            acceso = i.action == Intent.ACTION_SCREEN_ON
            if (acceso) h.postDelayed(giro, 2_000)
        }
    }

    // l'app davanti, dagli eventi di Android (letti a pezzi: solo quelli nuovi a ogni giro)
    private var davanti: String? = null
    private var letto = 0L
    // i video brevi di fila
    private var inizioBrevi = 0L
    private var ultimoBreve = 0L
    private var ultimaChiamata = 0L
    // la regola del mattino
    private var ultimoBlocco = 0L
    private var ultimaNotificaBlocco = 0L
    private var testoFisso = ""

    override fun onCreate() {
        super.onCreate()
        Servizio.canali(this) // (il canale degli avvisi)
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CANALE, "Guardiano della Plancia", NotificationManager.IMPORTANCE_MIN))
        val n = fissa("👀 Morgana tiene d'occhio il telefono")
        if (Build.VERSION.SDK_INT >= 34) startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE) else startForeground(ID, n)
        val filtro = IntentFilter().apply { addAction(Intent.ACTION_SCREEN_ON); addAction(Intent.ACTION_SCREEN_OFF) }
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(schermo, filtro, Context.RECEIVER_NOT_EXPORTED) else registerReceiver(schermo, filtro)
        acceso = getSystemService(PowerManager::class.java).isInteractive
        if (acceso) h.post(giro)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_STICKY

    override fun onDestroy() {
        acceso = false
        h.removeCallbacks(giro)
        try { unregisterReceiver(schermo) } catch (e: Exception) { /* già tolto */ }
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun fissa(testo: String): Notification = Notification.Builder(this, CANALE)
        .setSmallIcon(android.R.drawable.ic_menu_view)
        .setContentTitle("Morgana · Plancia")
        .setContentText(testo)
        .setContentIntent(apriPlancia(null, 90))
        .setOngoing(true)
        .build()

    private fun apriPlancia(blocco: String?, codice: Int): PendingIntent = PendingIntent.getActivity(this, codice,
        intentPlancia(blocco), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun intentPlancia(blocco: String?): Intent = Impostazioni.firmato(this, Intent(this, Principale::class.java)
        .putExtra("plancia", true).apply { if (blocco != null) putExtra("blocco", blocco) }
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

    private fun aggiornaDavanti() {
        val usm = getSystemService(UsageStatsManager::class.java) ?: return
        val adesso = System.currentTimeMillis()
        val ev = usm.queryEvents(if (letto == 0L) adesso - 3 * 3_600_000L else letto - 2_000, adesso) ?: return
        letto = adesso
        val e = UsageEvents.Event()
        while (ev.hasNextEvent()) {
            ev.getNextEvent(e)
            when (e.eventType) {
                UsageEvents.Event.MOVE_TO_FOREGROUND -> davanti = e.packageName
                UsageEvents.Event.MOVE_TO_BACKGROUND -> if (e.packageName == davanti) davanti = null
                16 -> davanti = null // schermo spento (SCREEN_NON_INTERACTIVE)
            }
        }
    }

    /** Un giro: guarda l'app davanti e decide. → tra quanto rifarlo (ms). */
    private fun controlla(): Long {
        val j = Plancia.json(this)
        if (!serve(j) || !Plancia.permessoUso(this)) {
            stopSelf()
            return 60_000L
        }
        aggiornaDavanti()
        val adesso = System.currentTimeMillis()
        val regola = Plancia.regolaInCorso(j)
        val guardia = j.optJSONObject("guardiano")
        val fisso = when {
            regola -> Plancia.compitiMattina(j).let { (f, t) -> "☀️ Regola del mattino: compiti $f su $t, poi si apre tutto" }
            guardia?.optBoolean("attivo") == true -> "👀 Ti avviso dopo ${soglia(guardia)} minuti di video brevi di fila"
            else -> "Morgana · Plancia"
        }
        if (fisso != testoFisso) {
            testoFisso = fisso
            getSystemService(NotificationManager::class.java).notify(ID, fissa(fisso))
        }
        val pkg = davanti
        if (pkg != null && regola) Plancia.bloccata(this, pkg, j)?.let { blocca(it) }
        if (guardia?.optBoolean("attivo") == true) {
            if (pkg != null && pkg in Plancia.appBrevi(j)) {
                if (inizioBrevi == 0L) inizioBrevi = adesso
                ultimoBreve = adesso
                val minuti = (adesso - inizioBrevi) / 60_000
                val soglia = soglia(guardia)
                if (minuti >= soglia && adesso - ultimaChiamata >= soglia * 60_000L) {
                    ultimaChiamata = adesso
                    chiama(j, pkg, minuti)
                }
            } else if (adesso - ultimoBreve > 90_000) inizioBrevi = 0L // una pausa vera (non un messaggio veloce)
        }
        return if (regola) 4_000L else 15_000L
    }

    private fun soglia(g: JSONObject) = g.optInt("minuti", 10).coerceIn(3, 120)

    private fun compitiAperti(j: JSONObject): Int {
        val oggi = Plancia.oggi()
        val l = j.optJSONArray("compiti") ?: return 0
        return (0 until l.length()).count { i ->
            val c = l.optJSONObject(i) ?: return@count false
            !c.optBoolean("fatto") && c.optString("giorno").let { it.isNotBlank() && it <= oggi }
        }
    }

    private fun chiama(j: JSONObject, pkg: String, minuti: Long) {
        val nome = j.optString("nome").trim().take(30)
        val aperti = compitiAperti(j)
        val dopo = when {
            aperti == 1 -> "Torniamo ai compiti? Te ne manca uno."
            aperti > 1 -> "Torniamo ai compiti? Te ne mancano $aperti."
            else -> "Facciamo una pausa dallo schermo?"
        }
        val testo = "👀 " + (if (nome.isNotEmpty()) "$nome, " else "") + "sono $minuti minuti di ${Plancia.nome(this, pkg)}. $dopo"
        Promemoria.chiamaSubito(this, testo)
    }

    /** Un'app non permessa durante la regola del mattino: la Plancia davanti (se Android lo lascia fare), se no un avviso. */
    private fun blocca(motivo: String) {
        val adesso = System.currentTimeMillis()
        if (adesso - ultimoBlocco < 3_000) return
        ultimoBlocco = adesso
        if (Settings.canDrawOverlays(this) || Plancia.eCasa(this)) {
            try {
                startActivity(intentPlancia(motivo))
                return
            } catch (e: Exception) {
                // Android non ha voluto: l'avviso
            }
        }
        if (adesso - ultimaNotificaBlocco < 120_000) return
        ultimaNotificaBlocco = adesso
        getSystemService(NotificationManager::class.java).notify(10, Notification.Builder(this, Servizio.CANALE_AVVISI)
            .setSmallIcon(android.R.drawable.ic_lock_idle_lock)
            .setContentTitle("☀️ Prima i compiti del mattino")
            .setContentText(motivo)
            .setStyle(Notification.BigTextStyle().bigText(motivo))
            .setContentIntent(apriPlancia(motivo, 91))
            .setAutoCancel(true)
            .build())
    }
}
