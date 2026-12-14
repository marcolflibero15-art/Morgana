package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TestoTest {
    @Test
    fun nomi() {
        assertEquals("citta caffe", Testo.semplice("Città & Caffè!"))
        assertEquals(4, Testo.somiglianza("WhatsApp", "whatsapp"))
        assertTrue(Testo.somiglianza("WhatsApp Business", "whatsapp") >= 3)
        assertTrue(Testo.somiglianza("Mamma ❤️", "mamma") >= 3)
        assertEquals(0, Testo.somiglianza("Spotify", "whatsapp"))
        assertTrue(Testo.somiglianza("YouTube Music", "music") >= 2)
    }

    @Test
    fun orari() {
        assertEquals(7 to 0, Testo.ora("7"))
        assertEquals(7 to 30, Testo.ora("7:30"))
        assertEquals(7 to 30, Testo.ora("07.30"))
        assertEquals(7 to 30, Testo.ora("7 e mezza"))
        assertEquals(19 to 15, Testo.ora("alle 19 e un quarto"))
        assertNull(Testo.ora("25:00"))
        assertNull(Testo.ora("domani"))
    }

    @Test
    fun messaggi() {
        assertEquals("whatsapp", Testo.tipoMessaggio("com.whatsapp"))
        assertEquals("sms", Testo.tipoMessaggio("com.google.android.apps.messaging"))
        assertNull(Testo.tipoMessaggio("com.spotify.music"))
        assertTrue(Testo.eRiassunto("WhatsApp", "3 nuovi messaggi"))
        assertTrue(Testo.eRiassunto("Mamma", "5 nuovi messaggi da 2 chat"))
        assertFalse(Testo.eRiassunto("Mamma", "A che ora torni?"))
    }
}
