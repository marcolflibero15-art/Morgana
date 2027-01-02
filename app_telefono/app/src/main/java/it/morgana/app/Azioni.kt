package it.morgana.app

import android.Manifest
import android.app.Activity
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.location.Geocoder
import android.location.Location
import android.location.LocationManager
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.Ringtone
import android.media.RingtoneManager
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.provider.AlarmClock
import android.provider.ContactsContract
import android.provider.Settings
import android.telephony.SmsManager
import android.view.KeyEvent
import org.json.JSONArray
import org.json.JSONObject

/**
 * Le cose che Morgana fa sul telefono: le chiede il PC (servizio sempre collegato) o la pagina dell'app (ponte).
 * Ognuna risponde {"ok": true/false, "testo": "…"} in italiano, da dire a voce.
 */
object Azioni {
    private var suoneria: Ringtone? = null
    private var torciaAccesa = false
    private val principale = Handler(Looper.getMainLooper())

    fun esegui(c: Context, d: JSONObject): JSONObject = try {
        when (d.optString("azione")) {
            "info" -> info(c)
            "apri_app" -> apriApp(c, d.optString("nome", d.optString("testo")))
            "chiama" -> chiama(c, d.optString("a"), d.optString("numero"))
            // il numero di una persona dalla rubrica (per il pulsante «📞 Chiama Mamma»: la chiamata la conferma lui)
            "contatto" -> contatto(c, d.optString("a")).let { chi ->
                if (chi == null) esito(if (!ha(c, Manifest.permission.READ_CONTACTS)) "Per trovare «${d.optString("a")}» mi serve il permesso Contatti."
                    else "Nella rubrica non trovo «${d.optString("a")}».", false)
                else esito("${chi.first}: ${chi.second}").put("nome", chi.first).put("numero", chi.second)
            }
            "sms" -> sms(c, d.optString("a"), d.optString("numero"), d.optString("testo"))
            "whatsapp" -> whatsapp(c, d.optString("a"), d.optString("numero"), d.optString("testo"))
            "rispondi" -> esito(NIENTE_NOTIFICHE, false)
            "sveglia" -> sveglia(c, d.optString("ora"), d.optString("testo"))
            "timer" -> timer(c, d.optInt("secondi", d.optInt("minuti", 0) * 60), d.optString("testo"))
            "torcia" -> torcia(c, d.optString("stato", "alterna"))
            "volume" -> volume(c, d.optString("stato", d.optString("valore")))
            "musica" -> musica(c, d.optString("stato", d.optString("valore", "play")))
            "musica_cerca" -> musicaCerca(c, d.optString("testo"))
            "batteria" -> batteria(c)
            "notifiche" -> notifiche()
            "trova" -> trova(c, d.optString("stato", "suona"))
            "posizione" -> posizione(c)
            "parcheggio" -> parcheggio(c, d.optString("stato", "dove"))
            "copia" -> copia(c, d.optString("testo"))
            "silenzioso" -> silenzioso(c, d.optString("stato", "on"))
            "riproduci" -> riproduci(c, d.optString("url"))
            "casa_qui" -> Luoghi.impostaCasa(c)
            "riattacca" -> Chiamate.riattacca(c)
            "calendario" -> Calendario.aParole(c, d.optInt("giorni", 2).coerceIn(1, 14))
            "in_corso" -> inCorso(c, d.optString("nome", d.optString("testo")))
            "ricorda_luogo" -> Luoghi.aggiungiPromemoria(c, d.optString("testo"), d.optString("stato", d.optString("quando", "arrivo")))
            "apri_link" -> Uri.parse(d.optString("url", d.optString("testo"))).let { u ->
                // solo indirizzi web: niente «tel:», «intent:» o altro che faccia partire cose da solo
                if (u.scheme == "https" || u.scheme == "http") avvia(c, Intent(Intent.ACTION_VIEW, u), "Apro il link sul telefono")
                else esito("Apro solo indirizzi web (https://…).", false)
            }
            "naviga" -> avvia(c, Intent(Intent.ACTION_VIEW, Uri.parse("google.navigation:q=" + Uri.encode(d.optString("testo")))),
                "Navigatore verso ${d.optString("testo")}")
            "impostazioni" -> impostazioni(c, d.optString("stato", d.optString("testo")))
            else -> esito("Non so fare «${d.optString("azione")}» sul telefono.", false)
        }
    } catch (e: SecurityException) {
        esito("Manca un permesso sul telefono (${e.message?.take(60)}): aprilo da Morgana → ⚙️ Permessi.", false)
    } catch (e: Exception) {
        esito("Non ci sono riuscita: ${e.message?.take(80)}", false)
    }

    private fun esito(testo: String, ok: Boolean = true) = JSONObject().put("ok", ok).put("testo", testo)

    /**
     * Wi-Fi, Bluetooth, dati, NFC, schermo, posizione…: Android non lascia accendere o spegnere queste cose alle app
     * (da Android 10): si apre il pannello giusto, e il tocco lo dà l'utente (come fanno Siri e Gemini su Android).
     */
    private fun impostazioni(c: Context, quale: String): JSONObject {
        val pannello = Build.VERSION.SDK_INT >= 29
        val (azione, detto) = when (quale.lowercase().trim()) {
            "wifi" -> (if (pannello) Settings.Panel.ACTION_WIFI else Settings.ACTION_WIFI_SETTINGS) to "il Wi-Fi"
            "internet", "dati" -> (if (pannello) Settings.Panel.ACTION_INTERNET_CONNECTIVITY else Settings.ACTION_WIRELESS_SETTINGS) to "internet e i dati"
            "bluetooth" -> Settings.ACTION_BLUETOOTH_SETTINGS to "il Bluetooth"
            "nfc" -> (if (pannello) Settings.Panel.ACTION_NFC else Settings.ACTION_NFC_SETTINGS) to "l'NFC"
            "volume" -> (if (pannello) Settings.Panel.ACTION_VOLUME else Settings.ACTION_SOUND_SETTINGS) to "il volume"
            "schermo", "luminosita", "luminosità" -> Settings.ACTION_DISPLAY_SETTINGS to "lo schermo e la luminosità"
            "batteria", "risparmio" -> Settings.ACTION_BATTERY_SAVER_SETTINGS to "il risparmio energetico"
            "posizione", "gps" -> Settings.ACTION_LOCATION_SOURCE_SETTINGS to "la posizione"
            "aereo" -> Settings.ACTION_AIRPLANE_MODE_SETTINGS to "la modalità aereo"
            "suoni", "suonerie" -> Settings.ACTION_SOUND_SETTINGS to "i suoni"
            "app" -> Settings.ACTION_APPLICATION_DETAILS_SETTINGS to "le impostazioni di Morgana"
            else -> Settings.ACTION_SETTINGS to "le impostazioni"
        }
        val intent = Intent(azione)
        if (azione == Settings.ACTION_APPLICATION_DETAILS_SETTINGS) intent.data = Uri.parse("package:${c.packageName}")
        val r = avvia(c, intent, "Apri ${detto}")
        if (r.optBoolean("ok")) r.put("testo", "Ecco $detto: Android vuole il tuo tocco per cambiarlo.")
        return r
    }

    // l'app non legge le notifiche delle altre app: è proprio quel permesso che fa bloccare l'installazione ad Android
    // quando l'app non arriva dal Play Store. Chi scrive lo sa Morgana sul PC (dalle notifiche di Windows).
    private const val NIENTE_NOTIFICHE = "Sul telefono non leggo le notifiche delle altre app (Android bloccherebbe " +
        "l'installazione): i messaggi li vedo dal PC, dove arrivano le notifiche di WhatsApp."

    private fun ha(c: Context, permesso: String) = c.checkSelfPermission(permesso) == PackageManager.PERMISSION_GRANTED

    /** Aprire un'altra app: dall'app aperta sempre; da chiusa solo con «mostra sopra le altre app», se no una notifica. */
    fun avvia(c: Context, intent: Intent, etichetta: String): JSONObject {
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (c is Activity || Principale.visibile || Piccola.aperta || Settings.canDrawOverlays(c)) {
            c.startActivity(intent)
            return esito("$etichetta.")
        }
        val pi = PendingIntent.getActivity(c, etichetta.hashCode(), intent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = Notification.Builder(c, Servizio.CANALE_AVVISI)
            .setSmallIcon(android.R.drawable.ic_menu_send)
            .setContentTitle("Morgana")
            .setContentText("Tocca qui: $etichetta")
            .setContentIntent(pi)
            .setAutoCancel(true)
            .build()
        (c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(etichetta.hashCode(), n)
        return esito("$etichetta: ti ho messo una notifica sul telefono, toccala (per farlo da sola serve il permesso «sopra le altre app»).")
    }

    private fun info(c: Context): JSONObject {
        val p = JSONObject()
            .put("contatti", ha(c, Manifest.permission.READ_CONTACTS))
            .put("chiamate", ha(c, Manifest.permission.CALL_PHONE))
            .put("sms", ha(c, Manifest.permission.SEND_SMS))
            .put("sopra_le_app", Settings.canDrawOverlays(c))
            .put("posizione", ha(c, Manifest.permission.ACCESS_FINE_LOCATION) || ha(c, Manifest.permission.ACCESS_COARSE_LOCATION))
            .put("calendario", ha(c, Manifest.permission.READ_CALENDAR))
            .put("casa", Luoghi.casa(c) != null)
            .put("riattaccare", Chiamate.permesso(c))
            .put("suoneria", Suonerie.scelta(c).substringBefore(':'))
            .put("voce_al_pc", Impostazioni.voceAlPc(c))
        return esito("${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}")
            .put("versione", BuildConfig.VERSION_NAME).put("permessi", p)
    }

    // --- App ----------------------------------------------------------------------------------------------------
    fun apriApp(c: Context, nome: String): JSONObject {
        if (nome.isBlank()) return esito("Quale app?", false)
        val pm = c.packageManager
        val lancio = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val cercato = Testo.nomeApp(nome)
        // tutte le app con l'icona sul telefono (Revolut, la banca, i giochi…): quella che somiglia di più al nome detto
        val migliore = pm.queryIntentActivities(lancio, 0)
            .filter { it.activityInfo.packageName != c.packageName }
            .map { it to Testo.somiglianza(it.loadLabel(pm).toString(), cercato) }
            .filter { it.second > 0 }
            .maxByOrNull { it.second }?.first
            ?: return esito("Sul telefono non trovo l'app «$nome».", false)
        val intent = pm.getLaunchIntentForPackage(migliore.activityInfo.packageName)
            ?: return esito("Non riesco ad aprire «$nome».", false)
        return avvia(c, intent, "Apro ${migliore.loadLabel(pm)}")
    }

    /** «A che punto è il download sul telefono?»: servirebbe leggere le notifiche delle altre app, che l'app non fa. */
    @Suppress("UNUSED_PARAMETER")
    private fun inCorso(c: Context, filtro: String): JSONObject =
        esito("Non vedo a che punto sono le altre app del telefono: per saperlo dovrei leggere le loro notifiche, e " +
              "l'app non lo fa (Android ne bloccherebbe l'installazione). Per i giochi di Steam chiedimelo: lo vedo dal PC.", false)

    // --- Contatti, chiamate, messaggi ---------------------------------------------------------------------------
    /** (nome, numero) del contatto che somiglia di più, dalla rubrica del telefono. */
    fun contatto(c: Context, nome: String): Pair<String, String>? {
        if (nome.isBlank() || !ha(c, Manifest.permission.READ_CONTACTS)) return null
        val campi = arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER)
        var migliore: Pair<String, String>? = null
        var punti = 0
        c.contentResolver.query(ContactsContract.CommonDataKinds.Phone.CONTENT_URI, campi, null, null, null)?.use { cur ->
            while (cur.moveToNext()) {
                val n = cur.getString(0) ?: continue
                val s = Testo.somiglianza(n, nome)
                if (s > punti) {
                    punti = s
                    migliore = n to (cur.getString(1) ?: "")
                }
            }
        }
        return migliore
    }

    private fun numero(c: Context, a: String, numero: String): Pair<String, String>? {
        val pulito = numero.filter { it.isDigit() || it == '+' }
        if (pulito.length >= 6) return (a.ifBlank { pulito }) to pulito
        return contatto(c, a)
    }

    /**
     * «Chiama Mamma»: la chiamata parte solo dopo il tuo tocco su «Chiama» (una finestra del telefono, che una pagina
     * o un messaggio non possono premere da soli). Senza il permesso Telefonate si apre il telefono con il numero.
     */
    fun confermaChiamata(a: Activity, numero: String, nome: String) {
        val pulito = numero.filter { it.isDigit() || it == '+' }
        if (pulito.length < 3) return
        val chi = nome.ifBlank { pulito }
        android.app.AlertDialog.Builder(a)
            .setTitle("📞 Chiamo $chi?")
            .setMessage(pulito)
            .setPositiveButton("Chiama") { _, _ ->
                val diretto = ha(a, Manifest.permission.CALL_PHONE)
                try {
                    a.startActivity(Intent(if (diretto) Intent.ACTION_CALL else Intent.ACTION_DIAL, Uri.parse("tel:$pulito")))
                } catch (e: Exception) {
                    a.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:$pulito")))
                }
            }
            .setNegativeButton("Annulla", null)
            .show()
    }

    private fun chiama(c: Context, a: String, numero: String): JSONObject {
        val chi = numero(c, a, numero)
            ?: return if (!ha(c, Manifest.permission.READ_CONTACTS)) esito("Per trovare «$a» mi serve il permesso Contatti.", false)
            else esito("Nella rubrica non trovo «$a».", false)
        val diretto = ha(c, Manifest.permission.CALL_PHONE)
        val intent = Intent(if (diretto) Intent.ACTION_CALL else Intent.ACTION_DIAL, Uri.parse("tel:" + chi.second))
        return avvia(c, intent, "Chiamo ${chi.first}")
    }

    private fun sms(c: Context, a: String, numero: String, testo: String): JSONObject {
        if (testo.isBlank()) return esito("Cosa devo scrivere?", false)
        val chi = numero(c, a, numero) ?: return esito("Nella rubrica non trovo «$a».", false)
        if (!ha(c, Manifest.permission.SEND_SMS)) {
            return avvia(c, Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + chi.second)).putExtra("sms_body", testo),
                "SMS a ${chi.first} pronto")
        }
        val sm = if (Build.VERSION.SDK_INT >= 31) c.getSystemService(SmsManager::class.java) else @Suppress("DEPRECATION") SmsManager.getDefault()
        sm.sendMultipartTextMessage(chi.second, null, sm.divideMessage(testo), null, null)
        return esito("SMS mandato a ${chi.first}.")
    }

    private fun whatsapp(c: Context, a: String, numero: String, testo: String): JSONObject {
        val chi = numero(c, a, numero)
        val num = chi?.second?.filter { it.isDigit() }?.let { if (it.length == 10) "39$it" else it } ?: ""
        val url = "https://wa.me/$num" + if (testo.isNotBlank()) "?text=" + Uri.encode(testo) else ""
        return avvia(c, Intent(Intent.ACTION_VIEW, Uri.parse(url)), "WhatsApp${if (chi != null) " con ${chi.first}" else ""}")
    }

    // --- Sveglie, timer --------------------------------------------------------------------------------------------
    private fun sveglia(c: Context, ora: String, testo: String): JSONObject {
        val (h, m) = Testo.ora(ora) ?: return esito("A che ora?", false)
        val intent = Intent(AlarmClock.ACTION_SET_ALARM)
            .putExtra(AlarmClock.EXTRA_HOUR, h).putExtra(AlarmClock.EXTRA_MINUTES, m)
            .putExtra(AlarmClock.EXTRA_MESSAGE, testo.ifBlank { "Morgana" })
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        return avvia(c, intent, "Sveglia alle $h:${"%02d".format(m)}")
    }

    private fun timer(c: Context, secondi: Int, testo: String): JSONObject {
        if (secondi <= 0) return esito("Per quanto tempo?", false)
        val intent = Intent(AlarmClock.ACTION_SET_TIMER)
            .putExtra(AlarmClock.EXTRA_LENGTH, secondi)
            .putExtra(AlarmClock.EXTRA_MESSAGE, testo.ifBlank { "Morgana" })
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        return avvia(c, intent, "Timer di ${if (secondi % 60 == 0) "${secondi / 60} minuti" else "$secondi secondi"}")
    }

    // --- Torcia, volume, musica, batteria ------------------------------------------------------------------------
    private fun torcia(c: Context, stato: String): JSONObject {
        val cm = c.getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true }
            ?: return esito("Questo telefono non ha la torcia.", false)
        val accendi = when (stato) { "on", "accendi" -> true; "off", "spegni" -> false; else -> !torciaAccesa }
        cm.setTorchMode(id, accendi)
        torciaAccesa = accendi
        return esito(if (accendi) "Torcia accesa." else "Torcia spenta.")
    }

    private fun volume(c: Context, stato: String): JSONObject {
        val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val flusso = AudioManager.STREAM_MUSIC
        val max = am.getStreamMaxVolume(flusso)
        when {
            stato == "su" -> am.adjustStreamVolume(flusso, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI)
            stato == "giu" || stato == "giù" -> am.adjustStreamVolume(flusso, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI)
            stato == "muto" -> am.adjustStreamVolume(flusso, AudioManager.ADJUST_MUTE, AudioManager.FLAG_SHOW_UI)
            stato.toIntOrNull() != null -> am.setStreamVolume(flusso, (stato.toInt().coerceIn(0, 100) * max + 50) / 100, AudioManager.FLAG_SHOW_UI)
            else -> return esito("Volume su, giù, muto o un numero da 0 a 100?", false)
        }
        return esito("Volume del telefono al ${am.getStreamVolume(flusso) * 100 / max}%.")
    }

    /** I tasti multimediali: valgono per qualsiasi app di musica che sta suonando (o ha suonato per ultima). */
    private fun musica(c: Context, stato: String): JSONObject {
        val tasto = when (stato) {
            "pausa" -> KeyEvent.KEYCODE_MEDIA_PAUSE
            "stop", "ferma" -> KeyEvent.KEYCODE_MEDIA_STOP
            "play" -> KeyEvent.KEYCODE_MEDIA_PLAY
            "avanti", "prossima" -> KeyEvent.KEYCODE_MEDIA_NEXT
            "indietro", "precedente" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
            else -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
        }
        val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, tasto))
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, tasto))
        if (tasto == KeyEvent.KEYCODE_MEDIA_STOP) { // non tutte le app hanno lo stop: la pausa ferma lo stesso
            am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_MEDIA_PAUSE))
            am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, KeyEvent.KEYCODE_MEDIA_PAUSE))
        }
        return esito(when (tasto) {
            KeyEvent.KEYCODE_MEDIA_PAUSE -> "Musica in pausa sul telefono."
            KeyEvent.KEYCODE_MEDIA_STOP -> "Musica fermata sul telefono."
            KeyEvent.KEYCODE_MEDIA_NEXT -> "Canzone dopo."
            KeyEvent.KEYCODE_MEDIA_PREVIOUS -> "Canzone prima."
            else -> "Musica sul telefono."
        })
    }

    /**
     * Un brano, un cantante o un genere («metti Ultimo»), con l'app di musica dell'utente, qualunque sia: Android ha una
     * richiesta fatta apposta («riproduci dalla ricerca») che Spotify, YouTube Music, Deezer, Amazon Music e le altre
     * capiscono e fanno partire da sole. Se ce ne sono più d'una: quella usata più di recente (con l'accesso ai dati di
     * utilizzo), se no la sceglie l'utente la prima volta («Sempre»). Nessuna app adatta: la ricerca su YouTube Music.
     */
    private fun musicaCerca(c: Context, testo: String): JSONObject {
        val cosa = testo.trim().take(200)
        if (cosa.isEmpty()) return musica(c, "play")
        val richiesta = Intent(android.provider.MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH)
            .putExtra(android.app.SearchManager.QUERY, cosa)
            .putExtra(android.provider.MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*")
        val adatte = c.packageManager.queryIntentActivities(richiesta, 0).map { it.activityInfo.packageName }.distinct()
        if (adatte.isEmpty()) {
            return avvia(c, Intent(Intent.ACTION_VIEW, Uri.parse("https://music.youtube.com/search?q=" + Uri.encode(cosa))),
                "Cerco «$cosa» su YouTube Music")
        }
        val scelta = if (adatte.size == 1) adatte[0] else usataDiRecente(c, adatte)
        if (scelta != null) richiesta.setPackage(scelta)
        val nome = scelta?.let { nomeApp(c, it) }
        return avvia(c, richiesta, if (nome != null) "Metto «$cosa» con $nome" else "Metto «$cosa»: scegli l'app di musica (con «Sempre» non te lo chiedo più)")
    }

    private fun usataDiRecente(c: Context, pacchetti: List<String>): String? {
        if (!Plancia.permessoUso(c)) return null
        return try {
            val usm = c.getSystemService(android.app.usage.UsageStatsManager::class.java) ?: return null
            val adesso = System.currentTimeMillis()
            usm.queryAndAggregateUsageStats(adesso - 30L * 86_400_000L, adesso)
                .filterKeys { it in pacchetti }.maxByOrNull { it.value.lastTimeUsed }?.key
        } catch (e: Exception) {
            null
        }
    }

    private fun nomeApp(c: Context, pacchetto: String): String? = try {
        c.packageManager.getApplicationLabel(c.packageManager.getApplicationInfo(pacchetto, 0)).toString()
    } catch (e: Exception) {
        null
    }

    private fun batteria(c: Context): JSONObject {
        val bm = c.getSystemService(Context.BATTERY_SERVICE) as BatteryManager
        val livello = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        val carica = bm.isCharging
        return esito("Telefono al $livello%${if (carica) ", in carica" else ""}.").put("livello", livello).put("in_carica", carica)
    }

    private fun notifiche(): JSONObject = esito(NIENTE_NOTIFICHE, false).put("notifiche", JSONArray())

    // --- Dove sei, dove hai parcheggiato -------------------------------------------------------------
    // Da chiamare FUORI dal filo principale (ponte e servizio lo fanno): la posizione nuova può volerci qualche secondo.
    fun posizione(c: Context): JSONObject {
        if (!ha(c, Manifest.permission.ACCESS_FINE_LOCATION) && !ha(c, Manifest.permission.ACCESS_COARSE_LOCATION)) {
            return esito("Per sapere dove sei mi serve il permesso Posizione: Morgana → ☰ → ⚙️ Impostazioni → 📱 Cosa può fare sul telefono → Altri permessi.", false)
        }
        val lm = c.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        var luogo: Location? = lm.getProviders(true).mapNotNull {
            try { lm.getLastKnownLocation(it) } catch (e: SecurityException) { null }
        }.maxByOrNull { it.time }
        val vecchia = luogo == null || System.currentTimeMillis() - luogo.time > 120_000
        if (vecchia && Build.VERSION.SDK_INT >= 30 && Looper.myLooper() != Looper.getMainLooper()) {
            val fornitore = when {
                lm.isProviderEnabled(LocationManager.GPS_PROVIDER) && ha(c, Manifest.permission.ACCESS_FINE_LOCATION) -> LocationManager.GPS_PROVIDER
                lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER) -> LocationManager.NETWORK_PROVIDER
                else -> null
            }
            if (fornitore != null) {
                val fatto = CountDownLatch(1)
                var nuova: Location? = null
                lm.getCurrentLocation(fornitore, null, Executors.newSingleThreadExecutor()) { nuova = it; fatto.countDown() }
                fatto.await(8, TimeUnit.SECONDS)
                if (nuova != null) luogo = nuova
            }
        }
        val l = luogo ?: return esito("Non riesco a sapere dove sei: la posizione del telefono è accesa?", false)
        var indirizzo = "%.5f, %.5f".format(Locale.ROOT, l.latitude, l.longitude)
        var citta = ""
        try {
            @Suppress("DEPRECATION")
            Geocoder(c, Locale.ITALY).getFromLocation(l.latitude, l.longitude, 1)?.firstOrNull()?.let { a ->
                indirizzo = listOfNotNull(a.thoroughfare?.let { v -> v + (a.subThoroughfare?.let { " $it" } ?: "") }, a.locality)
                    .joinToString(", ").ifBlank { a.getAddressLine(0) ?: indirizzo }
                citta = a.locality ?: a.subAdminArea ?: ""
            }
        } catch (e: Exception) {
            // senza internet: restano le coordinate
        }
        return esito("Sei in $indirizzo.").put("indirizzo", indirizzo).put("citta", citta)
            .put("lat", l.latitude).put("lon", l.longitude).put("precisione", l.accuracy.toInt())
    }

    private fun parcheggio(c: Context, stato: String): JSONObject {
        val prefs = c.getSharedPreferences("morgana", Context.MODE_PRIVATE)
        if (stato == "salva" || stato == "qui") {
            val p = posizione(c)
            if (!p.optBoolean("ok")) return p
            prefs.edit().putString("parcheggio", JSONObject().put("lat", p.getDouble("lat")).put("lon", p.getDouble("lon"))
                .put("indirizzo", p.optString("indirizzo")).put("quando", System.currentTimeMillis()).toString()).apply()
            return esito("Segnato: la macchina è in ${p.optString("indirizzo")}.")
        }
        val salvato = prefs.getString("parcheggio", null)
            ?: return esito("Non mi hai detto dove hai parcheggiato: la prossima volta dimmi «segna dove ho parcheggiato».", false)
        val j = JSONObject(salvato)
        val ora = java.text.SimpleDateFormat("HH:mm", Locale.ITALY).format(java.util.Date(j.optLong("quando")))
        val dove = j.optString("indirizzo")
        if (stato == "leggi") return esito("La macchina è in $dove (segnata alle $ora).")
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse("google.navigation:q=${j.getDouble("lat")},${j.getDouble("lon")}&mode=w"))
        return avvia(c, intent, "Ti porto alla macchina, in $dove (segnata alle $ora)")
    }

    // --- Silenzioso («buonanotte»): con il permesso «Non disturbare» passano solo sveglie e preferiti ---------------
    private fun silenzioso(c: Context, stato: String): JSONObject {
        val acceso = stato != "off" && stato != "spegni"
        val nm = c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (nm.isNotificationPolicyAccessGranted) {
            nm.setInterruptionFilter(if (acceso) NotificationManager.INTERRUPTION_FILTER_PRIORITY else NotificationManager.INTERRUPTION_FILTER_ALL)
            return esito(if (acceso) "Telefono in «non disturbare»: passano solo sveglie e preferiti." else "Telefono di nuovo normale.")
        }
        return try {
            (c.getSystemService(Context.AUDIO_SERVICE) as AudioManager).ringerMode =
                if (acceso) AudioManager.RINGER_MODE_VIBRATE else AudioManager.RINGER_MODE_NORMAL
            esito(if (acceso) "Telefono in vibrazione (per il vero «non disturbare» accendi il permesso in Morgana)." else "Suoneria di nuovo accesa.")
        } catch (e: SecurityException) {
            esito("Per il silenzioso serve il permesso «Non disturbare»: Morgana → ☰ → ⚙️ Impostazioni → 📱 Cosa può fare sul telefono → Altri permessi.", false)
        }
    }

    // --- La voce di Morgana sul telefono (modalità guida): un audio preparato dal PC, la musica si abbassa ------------
    private var lettore: android.media.MediaPlayer? = null

    private fun riproduci(c: Context, percorso: String): JSONObject {
        if (!percorso.startsWith("/media/")) return esito("Audio non valido.", false)
        val server = Impostazioni.server(c)
        val biscotto = Impostazioni.biscotto(c) ?: return esito("Il telefono non è collegato al PC.", false)
        val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val attributi = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
        val fuoco = android.media.AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
            .setAudioAttributes(attributi).build()
        lettore?.release()
        val mp = android.media.MediaPlayer()
        lettore = mp
        mp.setAudioAttributes(attributi)
        mp.setDataSource(c, Uri.parse(server + percorso), mapOf("Cookie" to biscotto))
        mp.setOnPreparedListener {
            am.requestAudioFocus(fuoco)
            it.start()
        }
        mp.setOnCompletionListener {
            am.abandonAudioFocusRequest(fuoco)
            it.release()
            if (lettore === it) lettore = null
        }
        mp.setOnErrorListener { p, _, _ ->
            am.abandonAudioFocusRequest(fuoco)
            p.release()
            if (lettore === p) lettore = null
            true
        }
        mp.prepareAsync()
        return esito("Lo leggo sul telefono.")
    }

    // --- Dal PC al telefono: un testo pronto da incollare -------------------------------------------------------------
    private fun copia(c: Context, testo: String): JSONObject {
        if (testo.isBlank()) return esito("Cosa devo copiare?", false)
        (c.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Morgana", testo))
        return esito("Copiato sul telefono: tieni premuto e «Incolla» dove vuoi.")
    }

    // --- «Trova il telefono»: suona forte anche col silenzioso, per 30 secondi ----------------------------------------
    private fun trova(c: Context, stato: String): JSONObject {
        suoneria?.stop()
        suoneria = null
        if (stato == "basta" || stato == "stop") return esito("Ok, smetto di suonare.")
        val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        am.setStreamVolume(AudioManager.STREAM_ALARM, am.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0)
        val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM) ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
        val r = RingtoneManager.getRingtone(c, uri) ?: return esito("Non riesco a far suonare il telefono.", false)
        r.audioAttributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build()
        r.play()
        suoneria = r
        val v = c.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
        v.vibrate(VibrationEffect.createWaveform(longArrayOf(0, 600, 400), 0))
        principale.postDelayed({ r.stop(); v.cancel(); if (suoneria === r) suoneria = null }, 30_000)
        return esito("Faccio suonare il telefono per 30 secondi.")
    }

    fun smettiDiSuonare(c: Context) {
        suoneria?.stop()
        suoneria = null
        (c.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator).cancel()
    }
}
