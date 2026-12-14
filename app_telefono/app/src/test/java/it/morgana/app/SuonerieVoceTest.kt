package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SuonerieVoceTest {
    @Test
    fun sceltaDellaSuoneria() {
        assertTrue(Suonerie.valida("predefinita"))
        assertTrue(Suonerie.valida("morgana:cristallo"))
        assertTrue(Suonerie.valida("telefono:content://media/internal/audio/media/12"))
        assertFalse(Suonerie.valida("morgana:inventata"))
        assertFalse(Suonerie.valida("telefono:file:///sdcard/x.mp3"))  // solo suonerie del telefono (content://)
        assertFalse(Suonerie.valida("qualcosa"))
        assertEquals(6, Suonerie.DI_MORGANA.size)
    }

    @Test
    fun ogniSuoneriaHaIlSuoCanale() {
        // Android non lascia cambiare il suono di un canale: la predefinita resta quella di sempre, le altre ne hanno uno
        assertEquals("chiamate_morgana", Suonerie.idCanale("predefinita"))
        val a = Suonerie.idCanale("morgana:aurora")
        val b = Suonerie.idCanale("morgana:arpa")
        assertTrue(a.startsWith("chiamate_morgana_"))
        assertNotEquals(a, b)
        assertEquals(a, Suonerie.idCanale("morgana:aurora"))  // sempre lo stesso per la stessa suoneria
    }

    @Test
    fun copiaDellaVoceSiSpegneSoloSeNonVa() {
        // l'app ha sentito parlare ma il riconoscimento non ha capito niente, e non è mai riuscito: non va
        assertTrue(CopiaVoce.incompatibile(appHaSentito = true, capitoQualcosa = false, riusciteprima = 0, erroreAudio = false))
        // già riuscita prima: era solo una frase non capita
        assertFalse(CopiaVoce.incompatibile(true, false, 3, false))
        // nessuno ha parlato: niente da dire
        assertFalse(CopiaVoce.incompatibile(false, false, 0, false))
        // capito a metà: il riconoscimento sentiva l'audio dell'app
        assertFalse(CopiaVoce.incompatibile(true, true, 0, false))
        // errore dell'audio: non va
        assertTrue(CopiaVoce.incompatibile(false, false, 5, true))
    }

    @Test
    fun ilWavPerIlPc() {
        val pcm = ByteArray(32_000) { (it % 7).toByte() }
        val w = CopiaVoce.wav(pcm)
        assertEquals(44 + pcm.size, w.size)
        assertEquals("RIFF", String(w, 0, 4))
        assertEquals("WAVE", String(w, 8, 4))
        assertEquals("data", String(w, 36, 4))
        // 16 kHz, mono, 16 bit
        assertEquals(16_000, (w[24].toInt() and 0xFF) or ((w[25].toInt() and 0xFF) shl 8) or ((w[26].toInt() and 0xFF) shl 16))
        assertEquals(1, w[22].toInt())
        assertEquals(16, w[34].toInt())
    }

    @Test
    fun ilVolume() {
        assertEquals(0.0, CopiaVoce.livello(ByteArray(3200), 3200), 1e-9)
        val forte = ByteArray(3200) { if (it % 2 == 1) 0x40 else 0 }  // 0x4000 = metà della scala
        assertEquals(0.5, CopiaVoce.livello(forte, 3200), 0.01)
    }
}
