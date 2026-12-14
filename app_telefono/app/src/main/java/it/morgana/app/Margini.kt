package it.morgana.app

import android.app.Activity
import android.os.Build
import android.view.View
import android.view.WindowInsets
import android.webkit.WebView
import android.widget.FrameLayout

/**
 * Da Android 15 le app si disegnano anche sotto le barre del telefono (in alto l'ora, in basso i tasti). La pagina
 * riceve quanto spazio lasciare libero sopra e sotto, e quando si apre la tastiera la pagina si accorcia invece di
 * finirci sotto (la riga per scrivere resta sempre visibile).
 */
object Margini {
    fun segui(a: Activity, radice: View, web: WebView, manda: (String) -> Unit) {
        if (Build.VERSION.SDK_INT < 35) return  // prima di Android 15 ci pensa il telefono da solo
        radice.setOnApplyWindowInsetsListener { _, ins ->
            val barre = ins.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
            val tastiera = ins.getInsets(WindowInsets.Type.ime()).bottom
            val p = web.layoutParams as FrameLayout.LayoutParams
            if (p.bottomMargin != tastiera) {
                p.bottomMargin = tastiera
                web.layoutParams = p
            }
            val d = a.resources.displayMetrics.density
            val alto = (barre.top / d).toInt()
            val basso = if (tastiera > 0) 0 else (barre.bottom / d).toInt()
            manda("window.morganaDaApp&&morganaDaApp.margini($alto,$basso)")
            WindowInsets.CONSUMED
        }
    }
}
