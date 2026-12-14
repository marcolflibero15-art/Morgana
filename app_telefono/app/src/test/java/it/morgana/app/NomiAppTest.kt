package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class NomiAppTest {
    private fun migliore(cercato: String, app: List<String>) =
        app.map { it to Testo.somiglianza(it, Testo.nomeApp(cercato)) }.filter { it.second > 0 }.maxByOrNull { it.second }?.first

    private val installate = listOf("Revolut", "WhatsApp", "Intesa Sanpaolo Mobile", "Google Maps", "Instagram", "Fotocamera",
        "Clash Royale", "Poste Italiane", "YouTube Music", "YouTube")

    @Test
    fun ogniAppInstallata() {
        assertEquals("Revolut", migliore("revolut", installate))
        assertEquals("Revolut", migliore("l'app di revolut", installate))
        assertEquals("Intesa Sanpaolo Mobile", migliore("intesa sanpaolo", installate))
        assertEquals("Clash Royale", migliore("clash royale", installate))
        assertEquals("YouTube", migliore("youtube", installate))
        assertEquals("YouTube Music", migliore("youtube music", installate))
    }

    @Test
    fun anchePronunciatoMale() {
        assertEquals("Revolut", migliore("rivolut", installate))
        assertEquals("WhatsApp", migliore("whats app", installate))
        assertEquals("Instagram", migliore("istagram", installate))
    }

    @Test
    fun nienteAppACaso() {
        assertEquals(null, migliore("netflix", installate))
        assertTrue(Testo.somiglianza("Revolut", "re") == 0)
    }
}
