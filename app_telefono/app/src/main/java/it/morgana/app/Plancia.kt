package it.morgana.app

import android.app.Activity
import android.app.AlarmManager
import android.app.AppOpsManager
import android.app.role.RoleManager
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.net.Uri
import android.os.Build
import android.os.Process
import android.provider.Settings
import android.telecom.TelecomManager
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.Calendar

/**
 * La Plancia: la schermata di Morgana che può prendere il posto della Home. I suoi dati (compiti, abitudini, piano della
 * giornata, soldi, regola del mattino, guardiano dei video brevi) restano sul telefono, in un posto solo che vedono l'app
 * intera, la versione piccola e il guardiano. Qui anche le cose che una pagina non sa: le app installate, il tempo passato
 * su ognuna oggi, la prossima sveglia del telefono e «Morgana come Home».
 */
object Plancia {
    private const val PREFS = "plancia"
    private const val MASSIMO = 600_000 // caratteri: anni di spese ci stanno larghi
    const val CASA = "it.morgana.app.Casa" // l'alias di Principale con la categoria HOME (spento finché l'utente non lo sceglie)

    // le app di video brevi da tenere d'occhio, se l'utente non ne sceglie altre
    val BREVI = listOf("com.zhiliaoapp.musically", "com.ss.android.ugc.trill", "com.instagram.android", "com.instagram.lite",
        "com.google.android.youtube", "com.facebook.katana", "com.facebook.lite", "com.snapchat.android", "com.reddit.frontpage",
        "com.twitter.android")

    // --- I dati ---------------------------------------------------------------------------------------------------------
    fun dati(c: Context): String = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("dati", "") ?: ""

    fun json(c: Context): JSONObject = try { JSONObject(dati(c).ifBlank { "{}" }) } catch (e: Exception) { JSONObject() }

    fun salva(c: Context, json: String): Boolean {
        if (json.length > MASSIMO) return false
        val j = try { JSONObject(json) } catch (e: Exception) { return false }
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("dati", j.toString()).apply()
        Guardiano.aggiorna(c, j) // acceso solo se serve (guardiano o regola del mattino)
        return true
    }

    // --- Le app installate (per la ricerca della Plancia) -------------------------------------------------------------
    fun app(c: Context): String {
        val pm = c.packageManager
        val trovate = pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
        val arr = JSONArray()
        trovate.map { it.activityInfo }.filter { it.packageName != c.packageName }.distinctBy { it.packageName }
            .map { it.packageName to (it.loadLabel(pm)?.toString() ?: it.packageName) }
            .sortedBy { it.second.lowercase() }
            .forEach { (p, n) -> arr.put(JSONObject().put("pkg", p).put("nome", n.take(40))) }
        return arr.toString()
    }

    fun nome(c: Context, pkg: String): String = try {
        c.packageManager.getApplicationLabel(c.packageManager.getApplicationInfo(pkg, 0)).toString()
    } catch (e: Exception) {
        pkg.substringAfterLast('.')
    }

    /** L'icona di un'app come immagine (data:image/png;base64), piccola. */
    fun icona(c: Context, pkg: String): String = try {
        val d = c.packageManager.getApplicationIcon(pkg)
        val b = Bitmap.createBitmap(96, 96, Bitmap.Config.ARGB_8888)
        d.setBounds(0, 0, 96, 96)
        d.draw(Canvas(b))
        val out = ByteArrayOutputStream()
        b.compress(Bitmap.CompressFormat.PNG, 100, out)
        "data:image/png;base64," + Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
    } catch (e: Exception) {
        ""
    }

    /** Apre un'app dalla Plancia. → "" se si è aperta, se no il perché (la regola del mattino, o non c'è). */
    fun apri(a: Activity, pkg: String): String {
        bloccata(a, pkg)?.let { return it }
        val i = a.packageManager.getLaunchIntentForPackage(pkg) ?: return "Non trovo quest'app sul telefono."
        return try {
            a.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            ""
        } catch (e: Exception) {
            "Quest'app non si apre."
        }
    }

    // --- La regola del mattino: finché i compiti del mattino non sono fatti, solo le app permesse -------------------------
    fun oggi(): String {
        val d = Calendar.getInstance()
        return "%04d-%02d-%02d".format(d.get(Calendar.YEAR), d.get(Calendar.MONTH) + 1, d.get(Calendar.DAY_OF_MONTH))
    }

    private fun minuti(hhmm: String, predefinito: Int): Int {
        val p = hhmm.split(":")
        val h = p.getOrNull(0)?.toIntOrNull() ?: return predefinito
        val m = p.getOrNull(1)?.toIntOrNull() ?: 0
        return (h * 60 + m).coerceIn(0, 24 * 60)
    }

    /** (fatti, quanti) dei compiti del mattino di oggi. */
    fun compitiMattina(j: JSONObject): Pair<Int, Int> {
        val r = j.optJSONObject("regola") ?: return 0 to 0
        val tutti = r.optJSONArray("compiti")?.length() ?: 0
        val f = r.optJSONObject("fatti")
        val fatti = if (f?.optString("giorno") == oggi()) (f.optJSONArray("quali")?.length() ?: 0) else 0
        return minOf(fatti, tutti) to tutti
    }

    /** La regola del mattino è in corso adesso (attiva, nell'orario, compiti non ancora finiti)? */
    fun regolaInCorso(j: JSONObject): Boolean {
        val r = j.optJSONObject("regola") ?: return false
        if (!r.optBoolean("attiva")) return false
        val d = Calendar.getInstance()
        val adesso = d.get(Calendar.HOUR_OF_DAY) * 60 + d.get(Calendar.MINUTE)
        if (adesso < minuti(r.optString("da", "04:00"), 240) || adesso >= minuti(r.optString("fino", "11:00"), 660)) return false
        val (fatti, tutti) = compitiMattina(j)
        return tutti > 0 && fatti < tutti
    }

    /** Le app che non si bloccano mai: Morgana, il telefono, le impostazioni, la Home, quelle di sistema dello schermo. */
    private fun sempreLibera(c: Context, pkg: String): Boolean {
        if (pkg == c.packageName || pkg == "android" || pkg.contains("systemui") || pkg.contains("launcher") ||
            pkg == "com.android.settings" || pkg.contains("emergency") || pkg == "com.android.phone" ||
            pkg.contains("dialer") || pkg.contains("incallui") || pkg.contains("permissioncontroller") ||
            pkg.contains("packageinstaller") || pkg.contains("inputmethod") || pkg.contains("keyboard")) return true
        val dialer = try { c.getSystemService(TelecomManager::class.java)?.defaultDialerPackage } catch (e: Exception) { null }
        if (pkg == dialer) return true
        val casa = c.packageManager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), PackageManager.MATCH_DEFAULT_ONLY)
        return pkg == casa?.activityInfo?.packageName
    }

    /** La regola del mattino blocca quest'app adesso? → il motivo da dire, o null. */
    fun bloccata(c: Context, pkg: String, j: JSONObject = json(c)): String? {
        if (!regolaInCorso(j) || sempreLibera(c, pkg)) return null
        val permesse = j.optJSONObject("regola")?.optJSONArray("permesse")
        for (i in 0 until (permesse?.length() ?: 0)) if (permesse!!.optString(i) == pkg) return null
        val (fatti, tutti) = compitiMattina(j)
        return "☀️ Regola del mattino: ${nome(c, pkg)} si apre dopo i compiti del mattino ($fatti su $tutti)."
    }

    // --- Il tempo sullo schermo di oggi (serve «Accesso ai dati di utilizzo», che l'utente dà nelle impostazioni) --------
    fun permessoUso(c: Context): Boolean = try {
        val ops = c.getSystemService(AppOpsManager::class.java)
        val modo = if (Build.VERSION.SDK_INT >= 29) ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), c.packageName)
        else @Suppress("DEPRECATION") ops.checkOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), c.packageName)
        modo == AppOpsManager.MODE_ALLOWED
    } catch (e: Exception) {
        false
    }

    fun chiediPermessoUso(a: Activity) {
        for (i in listOf(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS, Uri.parse("package:${a.packageName}")), Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))) {
            try {
                a.startActivity(i)
                android.widget.Toast.makeText(a, "Cerca Morgana e attiva «Consenti accesso all'utilizzo»", android.widget.Toast.LENGTH_LONG).show()
                return
            } catch (e: Exception) {
                // su alcuni telefoni la schermata vuole l'elenco intero
            }
        }
    }

    fun appBrevi(j: JSONObject): Set<String> {
        val scelte = j.optJSONObject("guardiano")?.optJSONArray("app")
        if (scelte == null || scelte.length() == 0) return BREVI.toSet()
        return (0 until scelte.length()).map { scelte.optString(it) }.filter { it.isNotBlank() }.toSet()
    }

    private fun mezzanotte(): Long = Calendar.getInstance().apply {
        set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
    }.timeInMillis

    private const val SCHERMO_SPENTO = 16 // UsageEvents.Event.SCREEN_NON_INTERACTIVE (Android 9+)

    /** Quanto tempo oggi su ogni app (dalle aperture e chiusure che Android annota). */
    private fun durate(c: Context, da: Long, a: Long): Map<String, Long> {
        val usm = c.getSystemService(UsageStatsManager::class.java) ?: return emptyMap()
        val ev = usm.queryEvents(da, a) ?: return emptyMap()
        val tot = HashMap<String, Long>()
        val aperte = HashMap<String, Long>()
        val e = UsageEvents.Event()
        fun chiudi(p: String, t: Long) {
            val inizio = aperte.remove(p) ?: return
            if (t > inizio) tot[p] = (tot[p] ?: 0L) + (t - inizio)
        }
        while (ev.hasNextEvent()) {
            ev.getNextEvent(e)
            val p = e.packageName ?: continue
            when (e.eventType) {
                UsageEvents.Event.MOVE_TO_FOREGROUND -> {
                    for (altra in aperte.keys.toList()) if (altra != p) chiudi(altra, e.timeStamp)
                    if (p !in aperte) aperte[p] = e.timeStamp
                }
                UsageEvents.Event.MOVE_TO_BACKGROUND -> chiudi(p, e.timeStamp)
                SCHERMO_SPENTO -> for (altra in aperte.keys.toList()) chiudi(altra, e.timeStamp)
            }
        }
        for (altra in aperte.keys.toList()) chiudi(altra, a)
        return tot
    }

    fun tempo(c: Context): JSONObject {
        if (!permessoUso(c)) return JSONObject().put("permesso", false)
        val adesso = System.currentTimeMillis()
        val tot = durate(c, mezzanotte(), adesso).filter { it.value >= 30_000 }
        val brevi = appBrevi(json(c))
        val lista = JSONArray()
        tot.entries.sortedByDescending { it.value }.take(10).forEach { (p, ms) ->
            lista.put(JSONObject().put("pkg", p).put("nome", nome(c, p)).put("min", ms / 60_000).put("breve", p in brevi))
        }
        return JSONObject().put("permesso", true)
            .put("totale", tot.values.sum() / 60_000)
            .put("brevi", tot.filterKeys { it in brevi }.values.sum() / 60_000)
            .put("app", lista)
    }

    /** L'app che si vede adesso (l'ultima aperta e non ancora chiusa, negli ultimi minuti), o null. */
    fun inPrimoPiano(c: Context): String? {
        val usm = c.getSystemService(UsageStatsManager::class.java) ?: return null
        val adesso = System.currentTimeMillis()
        val ev = usm.queryEvents(adesso - 3 * 3_600_000L, adesso) ?: return null
        val e = UsageEvents.Event()
        var ultima: String? = null
        while (ev.hasNextEvent()) {
            ev.getNextEvent(e)
            when (e.eventType) {
                UsageEvents.Event.MOVE_TO_FOREGROUND -> ultima = e.packageName
                UsageEvents.Event.MOVE_TO_BACKGROUND -> if (e.packageName == ultima) ultima = null
                SCHERMO_SPENTO -> ultima = null
            }
        }
        return ultima
    }

    // --- La prossima sveglia del telefono, e Morgana come Home -----------------------------------------------------------
    fun prossimaSveglia(c: Context): Long = try {
        c.getSystemService(AlarmManager::class.java)?.nextAlarmClock?.triggerTime ?: 0L
    } catch (e: Exception) {
        0L
    }

    fun eCasa(c: Context): Boolean = c.packageManager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),
        PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName == c.packageName

    fun stato(c: Context): JSONObject = JSONObject()
        .put("sveglia", prossimaSveglia(c))
        .put("casa", eCasa(c))
        .put("uso", permessoUso(c))
        .put("sopra", Settings.canDrawOverlays(c))
        .put("amici", BuildConfig.AMICI) // (la versione per gli amici non ha «aprire le app da sola»)

    /** «Usa la Plancia come Home»: sì accende l'alias e chiede ad Android di sceglierla; no la toglie. */
    fun scegliCasa(a: Activity, si: Boolean) {
        val alias = ComponentName(a.packageName, CASA)
        a.packageManager.setComponentEnabledSetting(alias,
            if (si) PackageManager.COMPONENT_ENABLED_STATE_ENABLED else PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
            PackageManager.DONT_KILL_APP)
        if (si && Build.VERSION.SDK_INT >= 29) {
            val rm = a.getSystemService(RoleManager::class.java)
            if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_HOME) && !rm.isRoleHeld(RoleManager.ROLE_HOME)) {
                try {
                    @Suppress("DEPRECATION")
                    a.startActivityForResult(rm.createRequestRoleIntent(RoleManager.ROLE_HOME), 41)
                    return
                } catch (e: Exception) {
                    // niente finestra di scelta: le impostazioni
                }
            }
        }
        for (azione in listOf(Settings.ACTION_HOME_SETTINGS, Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS, Settings.ACTION_SETTINGS)) {
            try {
                a.startActivity(Intent(azione))
                if (si) android.widget.Toast.makeText(a, "Scegli Morgana come app Home", android.widget.Toast.LENGTH_LONG).show()
                return
            } catch (e: Exception) {
                // la prossima
            }
        }
    }
}
