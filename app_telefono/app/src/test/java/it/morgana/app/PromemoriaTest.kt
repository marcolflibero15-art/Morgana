package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Calendar

class PromemoriaTest {
    private fun ora(anno: Int, mese: Int, giorno: Int, h: Int, m: Int) =
        Calendar.getInstance().apply { set(anno, mese - 1, giorno, h, m, 0); set(Calendar.MILLISECOND, 0) }.timeInMillis

    @Test
    fun loStessoPromemoriaDalPcEDalTelefono() {
        val t = ora(2030, 3, 4, 15, 0)
        // il PC lo manda senza il 📞, il telefono magari con: è lo stesso (stesso minuto, stesse parole)
        assertEquals(Promemoria.chiave("📞 Pallavolo!", t), Promemoria.chiave("pallavolo", t + 20_000))
        assertNotEquals(Promemoria.chiave("Pallavolo", t), Promemoria.chiave("Pallavolo", t + 120_000))
        assertNotEquals(Promemoria.chiave("Pallavolo", t), Promemoria.chiave("Dentista", t))
    }

    @Test
    fun laVoltaDopo() {
        val venerdi = ora(2030, 3, 1, 8, 0) // 1 marzo 2030: venerdì
        val lunedi = Promemoria.prossima(venerdi, "feriali")!!
        assertEquals(Calendar.MONDAY, Calendar.getInstance().apply { timeInMillis = lunedi }.get(Calendar.DAY_OF_WEEK))
        assertEquals(ora(2030, 3, 8, 8, 0), Promemoria.prossima(venerdi, "settimana"))
        assertEquals(ora(2030, 3, 15, 8, 0), Promemoria.prossima(venerdi, "due_settimane"))
        assertEquals(ora(2030, 4, 1, 8, 0), Promemoria.prossima(venerdi, "mese"))
        assertEquals(ora(2031, 3, 1, 8, 0), Promemoria.prossima(venerdi, "anno"))
        assertNull(Promemoria.prossima(venerdi, ""))
    }

    @Test
    fun loStessoScrittoInDueModi() {
        val t = ora(2030, 3, 4, 21, 30)
        // dal PC «Pallavolo (fino alle 23:00)», dal telefono «Pallavolo»: lo stesso (prima squillava due volte)
        assertTrue(Promemoria.stesso("Pallavolo (fino alle 23:00)", t, "📞 Pallavolo", t + 30_000))
        assertTrue(Promemoria.stesso("dentista", t, "Dentista con Luca", t))
        assertFalse(Promemoria.stesso("Pallavolo", t, "Pallavolo", t + 120_000))  // un'altra ora
        assertFalse(Promemoria.stesso("Pallavolo", t, "Dentista", t))
        assertFalse(Promemoria.stesso("(solo parentesi)", t, "Pallavolo", t))
        assertEquals(setOf("pallavolo"), Promemoria.parole("📞 Pallavolo (fino alle 23:00)"))
    }

    @Test
    fun saltaLeVolteGiaPassate() {
        // un promemoria «ogni giorno» rimasto indietro (telefono spento): la volta dopo è nel futuro, non ieri
        val vecchio = System.currentTimeMillis() - 5 * 86_400_000L
        assertTrue(Promemoria.prossima(vecchio, "giorno")!! > System.currentTimeMillis())
    }
}
