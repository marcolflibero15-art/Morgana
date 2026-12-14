# Crea l'app Android di Morgana (Morgana.apk). Usa Java 17 e gli strumenti Android già sul PC.
# L'app finisce in %LOCALAPPDATA%\Morgana\app\Morgana.apk e Morgana la offre dalla pagina /installa.
# Con -Play crea invece il pacchetto per il Play Store (MorganaPlay.aab, senza aggiornamenti da sé).
param([switch]$Online, [switch]$Play)
$ErrorActionPreference = "Continue"  # keytool e gradle scrivono anche messaggi normali sullo stderr
$qui = Split-Path -Parent $MyInvocation.MyCommand.Path
$locale = Join-Path $env:LOCALAPPDATA "Morgana"
New-Item -ItemType Directory -Force (Join-Path $locale "app") | Out-Null

# Java 17
$jdk = Get-ChildItem (Join-Path $env:LOCALAPPDATA "Nova\jdk") -Directory -Filter "jdk-17*" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($jdk) { $env:JAVA_HOME = $jdk.FullName }
elseif (Test-Path "$env:ProgramFiles\Android\Android Studio\jbr\bin\java.exe") { $env:JAVA_HOME = "$env:ProgramFiles\Android\Android Studio\jbr" }
else { throw "Manca Java 17" }

$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA "Android\Sdk"

# la firma dell'app (sempre la stessa: così gli aggiornamenti si installano sopra la versione vecchia)
$firma = Join-Path $locale "app_firma.jks"
$parola = Join-Path $locale "app_firma.txt"
if (-not (Test-Path $firma)) {
    $p = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
    Set-Content -Path $parola -Value $p -Encoding ascii -NoNewline
    & "$env:JAVA_HOME\bin\keytool.exe" -genkeypair -keystore $firma -alias morgana -keyalg RSA -keysize 2048 -validity 20000 `
        -dname "CN=Morgana, O=Morgana, C=IT" -storepass $p -keypass $p | Out-Null
}

# l'indirizzo del PC (Tailscale)
$ts = (Get-Command tailscale -ErrorAction SilentlyContinue).Source
if (-not $ts) { $ts = "C:\Program Files\Tailscale\tailscale.exe" }
$server = ""
try { $server = "https://" + ((& $ts status --json | ConvertFrom-Json).Self.DNSName.TrimEnd(".")) } catch { }

# la versione sale a ogni creazione
$fileVersione = Join-Path $locale "app_versione.txt"
$versione = 1
if (Test-Path $fileVersione) { $versione = [int](Get-Content $fileVersione) + 1 }

# dove la versione per gli amici trova i suoi aggiornamenti: il progetto GitHub collegato in Morgana (utente/morgana)
$github = ""
$fileGithub = Join-Path $locale "github_repo.txt"
if (Test-Path $fileGithub) { $github = ((Get-Content $fileGithub -Raw) -replace "[^A-Za-z0-9._/-]", "").Trim() }

Set-Location $qui
$comuni = @("-Pmorgana.versione=$versione", "--console=plain")
if (-not $Online) { $comuni += "--offline" }
if ($Play) {
    # il pacchetto per il Play Store: si carica a mano nella Play Console (vedi la Guida). Il numero di versione è lo
    # stesso delle altre app, ma qui non si fa salire: lo fanno solo le app da dare agli amici.
    $versionePlay = $versione - 1
    if ($versionePlay -lt 1) { $versionePlay = 1 }
    & .\gradlew.bat bundlePlayRelease "-Pmorgana.server=" "-Pmorgana.versione=$versionePlay" "--console=plain" $(if (-not $Online) { "--offline" })
    if ($LASTEXITCODE -ne 0) { throw "Compilazione (Play Store) non riuscita" }
    $aab = Join-Path $locale "app_build\app\outputs\bundle\playRelease\app-play-release.aab"
    Copy-Item $aab (Join-Path $locale "app\MorganaPlay.aab") -Force
    Write-Output "FATTO: MorganaPlay.aab (versione 1.$versionePlay) in $(Join-Path $locale 'app')"
    return
}
# 1) la versione per gli amici (da sola, meno permessi): nella pagina di installazione e nella cartella
#    «Morgana per gli amici» sul Desktop (con OneDrive, il suo link funziona anche a PC spento). Non porta dentro
#    l'indirizzo di questo PC: si pubblica anche su GitHub, dove chiunque la può scaricare.
& .\gradlew.bat assembleAmiciRelease "-Pmorgana.server=" "-Pmorgana.github=$github" @comuni
if ($LASTEXITCODE -ne 0) { throw "Compilazione (amici) non riuscita" }
$amici = Join-Path $locale "app_build\app\outputs\apk\amici\release\app-amici-release.apk"
Copy-Item $amici (Join-Path $locale "app\MorganaAmici.apk") -Force
$cartellaAmici = Join-Path ([Environment]::GetFolderPath("Desktop")) "Morgana per gli amici"
New-Item -ItemType Directory -Force $cartellaAmici | Out-Null
Copy-Item $amici (Join-Path $cartellaAmici "MorganaAmici.apk") -Force  # sopra quello di prima: il link resta lo stesso
$guidaAmici = Join-Path $qui "..\web\come_installare.pdf"
if (Test-Path $guidaAmici) { Copy-Item $guidaAmici (Join-Path $cartellaAmici "Come installare Morgana.pdf") -Force }
# 2) la versione completa (quella collegata al PC), con le prove
& .\gradlew.bat assembleCompletaRelease testCompletaReleaseUnitTest "-Pmorgana.server=$server" @comuni
if ($LASTEXITCODE -ne 0) { throw "Compilazione non riuscita" }
$apk = Join-Path $locale "app_build\app\outputs\apk\completa\release\app-completa-release.apk"
Copy-Item $apk (Join-Path $locale "app\Morgana.apk") -Force
Set-Content -Path $fileVersione -Value $versione -Encoding ascii
# l'impronta della firma: Morgana la pubblica in /.well-known/assetlinks.json, così il QR apre direttamente l'app
$p = Get-Content $parola -Raw
$impronta = (& "$env:JAVA_HOME\bin\keytool.exe" -list -v -keystore $firma -alias morgana -storepass $p 2>$null |
    Select-String "SHA256:" | Select-Object -First 1).Line -replace ".*SHA256:\s*", ""
if ($impronta) { Set-Content -Path (Join-Path $locale "app\impronta.txt") -Value $impronta.Trim() -Encoding ascii }
Write-Output "FATTO: Morgana.apk e MorganaAmici.apk versione 1.$versione per $server (copia per gli amici in $cartellaAmici; aggiornamenti amici da: $(if ($github) { $github } else { 'nessun GitHub' }))"
