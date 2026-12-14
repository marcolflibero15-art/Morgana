package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Test

class SceltaTest {
    private val note = listOf("Nonno", "Castrovillari", "Simp Music", "Dead by Daylight", "Rell")

    @Test
    fun `vince la frase con un nome che conosce`() {
        assertEquals(1, Scelta.migliore(listOf("chiama nono", "chiama nonno"), floatArrayOf(0.82f, 0.78f), note))
        assertEquals(1, Scelta.migliore(listOf("metti sim music", "metti Simp Music"), null, note))
        assertEquals(2, Scelta.migliore(listOf("gioco a dead by de light", "gioco a dead bay daylight", "gioco a Dead by Daylight"), null, note))
    }

    @Test
    fun `senza nomi noti resta la piu sicura`() {
        assertEquals(0, Scelta.migliore(listOf("che tempo fa domani", "che tempo fa d'amare"), floatArrayOf(0.9f, 0.4f), note))
        assertEquals(1, Scelta.migliore(listOf("accendi la luce", "accendi la luce del bagno"), floatArrayOf(0.5f, 0.7f), note))
        assertEquals(0, Scelta.migliore(listOf("ciao"), null, note))
    }

    @Test
    fun `un nome noto non ribalta una frase molto piu sicura`() {
        assertEquals(0, Scelta.migliore(listOf("chiama la nonna", "chiama Nonno la"), floatArrayOf(0.95f, 0.30f), note))
    }

    @Test
    fun `parole intere, senza accenti e maiuscole`() {
        assertEquals(1, Scelta.note("vado a CASTROVILLARI domani", note))
        assertEquals(0, Scelta.note("nonnorama", note))
    }
}
