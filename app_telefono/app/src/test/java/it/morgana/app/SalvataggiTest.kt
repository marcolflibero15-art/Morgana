package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SalvataggiTest {
    @Test fun nomiSemplici() {
        assertEquals("faro nella tempesta.jpg", Salvataggi.nomeBuono("faro nella tempesta.jpg", "image/jpeg"))
        assertEquals("Morgana.png", Salvataggi.nomeBuono("", "image/png"))
        assertEquals("Braccio robotico.mp4", Salvataggi.nomeBuono("Braccio robotico.webm", "video/mp4"))
    }

    @Test fun maiPercorsiNeAltriTipi() {
        assertEquals("etc passwd.jpg", Salvataggi.nomeBuono("../../etc/passwd.x", "image/jpeg"))
        assertNull(Salvataggi.nomeBuono("app.apk", "application/vnd.android.package-archive"))
        assertNull(Salvataggi.nomeBuono("pagina.html", "text/html"))
    }
}
