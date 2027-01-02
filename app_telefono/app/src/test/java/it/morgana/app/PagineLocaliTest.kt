package it.morgana.app

import java.io.File
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PagineLocaliTest {
    @Test
    fun laFiguraVivaSiPuoChiedere() {
        val strati = File("../../web/viva").listFiles().orEmpty()
        assertTrue("mancano gli strati", strati.map { it.name }.containsAll(listOf("viva.json", "umori.json", "figura.webp")))
        for (f in strati) assertTrue(f.name, PagineLocali.ammesso("viva/${f.name}"))
    }

    @Test
    fun lePagineELeLibrerie() {
        for (f in listOf("telefono.html", "telefono.js", "avatar_vivo.js", "avatar_seduta.js", "viva_facce.js", "viva_scintille.js", "umori.js", "sapere.json", "casa.css",
            "lib/three/build/three.module.js", "lib/three/addons/loaders/STLLoader.js")) assertTrue(f, PagineLocali.ammesso(f))
    }

    @Test
    fun nienteFuoriDalleSueCartelle() {
        for (f in listOf("", "../telefono.html", "viva/../telefono.html", "viva/", "viva/altro/a.webp", "viva/a.apk", "volto/fronte.png",
            "lib/three/../../telefono.js")) assertFalse(f, PagineLocali.ammesso(f))
    }
}
