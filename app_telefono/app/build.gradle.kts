plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// l'indirizzo del PC (Tailscale) lo mette crea_app.ps1; i file della compilazione stanno fuori da OneDrive
val server: String = (project.findProperty("morgana.server") as String?) ?: ""
val versione: Int = (project.findProperty("morgana.versione") as String?)?.toIntOrNull() ?: 1
// il progetto GitHub da cui la versione per gli amici si aggiorna: il suo numero o «utente/morgana» (vuoto = niente)
val github: String = ((project.findProperty("morgana.github") as String?) ?: "").filter { it.isLetterOrDigit() || it in "-._/" }
val locale: String = System.getenv("LOCALAPPDATA") ?: rootDir.absolutePath
layout.buildDirectory.set(file("$locale/Morgana/app_build/app"))
val firma = file("$locale/Morgana/app_firma.jks")
// la versione per gli amici si pubblica in rete: ha una firma sua, che non dice chi l'ha fatta
val firmaAltri = file("$locale/Morgana/app_firma_altri.jks")
// le pagine da mettere nell'app (di solito quelle della cartella web; crea_app.ps1 può darne una copia ripulita)
val web: String = (project.findProperty("morgana.web") as String?)?.ifBlank { null } ?: "$rootDir/../web"

// la pagina del telefono dentro l'app, per usarla da sola (senza PC): copiata dalla cartella web a ogni creazione
val pagine = layout.buildDirectory.dir("pagine")
val copiaPagine by tasks.registering(Sync::class) {  // (Sync: i file tolti dalla cartella web spariscono anche da qui)
    // (lo squillo no: è la suoneria «classica» dell'app, vedi PagineLocali)
    from(web) {
        include("telefono.html", "telefono.js", "assenti.json", "plancia.js", "leggera.js", "chat_passate.js", "app_su_misura.js", "loghi.js", "lato_tel.js", "casa.js", "casa.css", "su_misura.json", "su_misura_testa.html", "ponte.js", "parlato.js", "capire.js", "sapere.js", "sapere.json", "temi.js", "icona.png", "ologramma.html",
                "ologramma.js", "mani_lisce.js", "occhio_mani.js", "maglia.js",
                "gesti_mani.js", "leggenda_mani.js", "voce_mani.js", "voce_mani.json", "orecchio_mani.js",
                "intenzioni_mani.js", "smontaggio.js", "componenti.js", "parti.js", "peso.js", "righello.js", "tremf.js", "visore.js",
                "movimenti.js", "filmato.js")
        include("avatar_vivo.js", "avatar_seduta.js", "viva_facce.js", "viva_scintille.js", "viva_segni.js", "umori.js", "viva/**")  // la figura viva della chiamata, con i suoi strati
        exclude("viva/seduta.webp")  // lei seduta serve solo alla barra di Windows
        // le librerie 3D del laboratorio olografico (solo quelle che usa)
        include("lib/three/build/three.module.js", "lib/three/addons/loaders/STLLoader.js", "lib/three/addons/loaders/GLTFLoader.js",
                "lib/three/addons/loaders/OBJLoader.js",
                "lib/three/addons/utils/BufferGeometryUtils.js")
    }
    into(pagine.map { it.dir("web") })
}
tasks.named("preBuild") { dependsOn(copiaPagine) }
val parolaFirma: String = file("$locale/Morgana/app_firma.txt").let { if (it.exists()) it.readText().trim() else "" }
val parolaFirmaAltri: String = file("$locale/Morgana/app_firma_altri.txt").let { if (it.exists()) it.readText().trim() else "" }

android {
    namespace = "it.morgana.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "it.morgana.app"
        minSdk = 26
        targetSdk = 35
        versionCode = versione
        versionName = "1.$versione"
        buildConfigField("String", "SERVER", "\"$server\"")
        buildConfigField("String", "GITHUB", "\"$github\"")
        // il QR del PC (https://<pc>/collega?codice=…) apre direttamente l'app
        manifestPlaceholders["morganaHost"] = server.removePrefix("https://").removePrefix("http://").substringBefore("/")
            .ifBlank { "morgana.invalid" }
    }
    buildFeatures { buildConfig = true }
    sourceSets.getByName("main").assets.srcDir(pagine)

    signingConfigs {
        create("morgana") {
            storeFile = firma
            storePassword = parolaFirma
            keyAlias = "morgana"
            keyPassword = parolaFirma
        }
        create("altri") {
            storeFile = firmaAltri
            storePassword = parolaFirmaAltri
            keyAlias = "morgana"
            keyPassword = parolaFirmaAltri
        }
    }

    // due versioni: «completa» (quella collegata al PC) e «amici» (da sola, con meno permessi: si installa senza
    // storie e si passa agli amici). Nessuna delle due porta dentro di sé un'altra app (Android lo vede di cattivo
    // occhio): quella per gli amici si scarica dal link, o la completa se la porta giù dal PC quando serve.
    flavorDimensions += "uso"
    productFlavors {
        create("completa") {
            dimension = "uso"
            applicationId = "it.morgana.app"
            signingConfig = signingConfigs.getByName("morgana")
            buildConfigField("boolean", "AMICI", "false")
        }
        create("amici") {
            dimension = "uso"
            // (fino alla 1.43 era it.morgana.amici, con l'altra firma: con un nome nuovo si installa accanto, senza conflitti)
            applicationId = "it.morgana.libera"
            signingConfig = signingConfigs.getByName("altri")
            buildConfigField("boolean", "AMICI", "true")
        }
        // per il Play Store (crea_app.ps1 -Play): come quella per gli amici, ma senza aggiornarsi da sola (lì gli
        // aggiornamenti li fa solo il Play Store) e senza il permesso di installare app
        create("play") {
            dimension = "uso"
            applicationId = "it.morgana.assistente"
            signingConfig = signingConfigs.getByName("morgana")
            buildConfigField("boolean", "AMICI", "true")
            buildConfigField("String", "GITHUB", "\"\"")
        }
    }

    buildTypes {
        getByName("release") {
            // via i pezzi delle librerie che l'app non usa (il codice di Morgana resta intero: proguard-rules.pro)
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
        getByName("debug") {
            signingConfig = signingConfigs.getByName("morgana")
        }
    }
    lint {
        checkReleaseBuilds = false
        abortOnError = false
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")  // (nelle prove sul PC il JSON di Android è finto)
}
