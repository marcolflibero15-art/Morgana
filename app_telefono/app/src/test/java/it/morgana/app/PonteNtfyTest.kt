package it.morgana.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class PonteNtfyTest {
    private val chiave = ByteArray(32) { it.toByte() }

    @Test
    fun `legge un messaggio cifrato dal PC`() {
        // fatto da morgana/ponte.py con la stessa chiave (0, 1, 2… 31)
        val testo = "kbNkN6OTzgzrI0PNKIneQMyhwgitgSpLD_RuzAa8hNWTH6JYmbo6Ma_dCtD5nhBsGaxamb84P9Q2ANdyIrgS5G_QnKwI5G9A4VNtG26Lco-v0pNs15IM2qheBJ8LewMTKSJVatBwQqg8lAz3ZgIi83pUZi1GAvLyKrxc_vs4"
        val d = PonteNtfy.decifra(chiave, "mrgtel", testo, adesso = 1797091807265L)
        assertNotNull(d)
        assertEquals("app", d!!.getString("t"))
        assertEquals("Ciao è Morgana", d.getJSONObject("d").getString("testo"))
    }

    @Test
    fun `andata e ritorno, e niente doppioni`() {
        val adesso = 1_800_000_000_000L
        val t = PonteNtfy.cifra(chiave, "mrgpc", JSONObject().put("t", "app").put("d", JSONObject().put("tipo", "info")), adesso)
        assertEquals("info", PonteNtfy.decifra(chiave, "mrgpc", t, adesso)!!.getJSONObject("d").getString("tipo"))
        assertNull("lo stesso messaggio due volte", PonteNtfy.decifra(chiave, "mrgpc", t, adesso))
    }

    @Test
    fun `rifiuta canale sbagliato, chiave sbagliata e messaggi vecchi`() {
        val adesso = 1_800_000_000_000L
        val t1 = PonteNtfy.cifra(chiave, "mrgpc", JSONObject().put("x", 1), adesso)
        assertNull(PonteNtfy.decifra(chiave, "mrgtel", t1, adesso))
        val t2 = PonteNtfy.cifra(chiave, "mrgpc", JSONObject().put("x", 2), adesso)
        assertNull(PonteNtfy.decifra(ByteArray(32), "mrgpc", t2, adesso))
        val t3 = PonteNtfy.cifra(chiave, "mrgpc", JSONObject().put("x", 3), adesso)
        assertNull(PonteNtfy.decifra(chiave, "mrgpc", t3, adesso + 11 * 60_000L))
        assertNull(PonteNtfy.decifra(chiave, "mrgpc", "spazzatura", adesso))
    }

    @Test
    fun `configurazione completa o niente`() {
        assertNotNull(PonteNtfy.leggi("""{"chiave":"AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8","pc":"a","tel":"b","gettone":"g"}"""))
        assertNull(PonteNtfy.leggi("""{"chiave":"AAEC","pc":"a","tel":"b","gettone":"g"}"""))
        assertNull(PonteNtfy.leggi("{}"))
        assertNull(PonteNtfy.leggi(null))
    }
}
