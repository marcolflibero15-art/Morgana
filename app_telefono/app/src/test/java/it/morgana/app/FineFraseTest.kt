package it.morgana.app

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FineFraseTest {
    @Test
    fun `una frase a meta aspetta di piu`() {
        for (t in listOf("chiamami domani alle", "metti la musica e", "ricordami il dentista", "chiamami domani", "Morgana, svegliami", "scrivi a"))
            assertTrue(t, FineFrase.aMeta(t))
        assertTrue(FineFrase.pausa("chiamami domani alle") > FineFrase.pausa("che tempo fa domani"))
    }

    @Test
    fun `una frase finita parte subito`() {
        for (t in listOf("che tempo fa domani", "accendi la luce", "chiamami domani alle 3", "ricordami il pane quando esco", "svegliami tra mezz'ora", "ok"))
            assertFalse(t, FineFrase.aMeta(t))
    }

    @Test
    fun `finche si sente parlare non si chiude ma non per sempre`() {
        assertTrue(FineFrase.parlaAncora(200, 1_600))
        assertFalse(FineFrase.parlaAncora(900, 1_600))
        assertFalse(FineFrase.parlaAncora(100, 4_500)) // rumore continuo: si chiude lo stesso
    }
}
