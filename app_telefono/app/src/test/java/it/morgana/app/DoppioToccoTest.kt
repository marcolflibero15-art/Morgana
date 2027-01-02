package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DoppioToccoTest {
    @Test
    fun dueToccoVeloci() {
        val d = DoppioTocco()
        assertFalse(d.cambio(100_000)) // primo tocco: lo schermo si spegne
        assertTrue(d.cambio(100_350)) // secondo tocco dopo 350 ms: Morgana
    }

    @Test
    fun dueToccoLenti() {
        val d = DoppioTocco()
        assertFalse(d.cambio(100_000))
        assertFalse(d.cambio(101_500)) // un secondo e mezzo dopo: è solo spegnere e riaccendere
    }

    @Test
    fun treToccoUnaVoltaSola() {
        val d = DoppioTocco()
        val esiti = listOf(100_000L, 100_300L, 100_600L, 100_900L).map { d.cambio(it) }
        assertEquals(1, esiti.count { it })
    }

    @Test
    fun pausaDopoIlLancio() {
        val d = DoppioTocco()
        d.cambio(100_000)
        assertTrue(d.cambio(100_300))
        d.cambio(102_000)
        assertFalse(d.cambio(102_300)) // entro 4 secondi dal lancio: niente
        d.cambio(105_000)
        assertTrue(d.cambio(105_300)) // dopo: di nuovo
    }

    @Test
    fun maiInChiamataNeSpento() {
        val d = DoppioTocco()
        d.cambio(100_000, inChiamata = true)
        assertFalse(d.cambio(100_300, inChiamata = true)) // il sensore di vicinanza durante una telefonata
        val e = DoppioTocco()
        e.cambio(100_000, attivo = false)
        assertFalse(e.cambio(100_300, attivo = false)) // spento dalle impostazioni
    }

    @Test
    fun appenaAcceso() {
        val d = DoppioTocco()
        assertFalse(d.cambio(200)) // il telefono si è appena acceso: un cambio solo non basta
        assertTrue(d.cambio(500))
    }
}
