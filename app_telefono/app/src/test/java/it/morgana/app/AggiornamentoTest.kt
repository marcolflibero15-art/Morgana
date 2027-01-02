package it.morgana.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AggiornamentoTest {
    private val scheda = """{"name":"Versione 54","assets":[
        {"name":"MorganaPC.zip","url":"https://api.github.com/repos/a/b/releases/assets/1"},
        {"name":"app.json","url":"https://api.github.com/repos/a/b/releases/assets/2"},
        {"name":"MorganaAmici.apk","url":"https://altrove.esempio/app.apk"}]}"""

    @Test
    fun trovaIlFileNellaSchedaDellaVersione() =
        assertEquals("https://api.github.com/repos/a/b/releases/assets/2", Aggiornamento.indirizzoFile(scheda, "app.json"))

    @Test
    fun soloDaGitHub() = assertNull(Aggiornamento.indirizzoFile(scheda, "MorganaAmici.apk"))

    @Test
    fun seNonCeNonInventa() {
        assertNull(Aggiornamento.indirizzoFile(scheda, "altro.apk"))
        assertNull(Aggiornamento.indirizzoFile("{}", "app.json"))
    }
}
