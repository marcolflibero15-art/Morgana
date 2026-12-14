@echo off
chcp 65001 >nul
title Morgana - installo l'app sul telefono con il cavo
rem Quando Play Protect blocca l'installazione dal browser («App bloccata per proteggere il dispositivo»), dal PC con
rem il cavo USB si installa lo stesso file (firmato dall'utente). Dopo, l'app si aggiorna da sola.
set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
set "APK=%LOCALAPPDATA%\Morgana\app\Morgana.apk"
echo.
echo  ==============================================
echo     MORGANA - installo l'app sul telefono
echo  ==============================================
echo.
if not exist "%ADB%" ( echo  [ERRORE] Mancano gli strumenti Android sul PC. & pause & exit /b 1 )
if not exist "%APK%" ( echo  [ERRORE] L'app non e' ancora pronta sul PC. & pause & exit /b 1 )
echo  1. Sul telefono: Debug USB acceso (Impostazioni ^> Opzioni sviluppatore ^> Debug USB).
echo  2. Collega il telefono al PC con il cavo USB.
echo  3. Sul telefono compare «Consentire il debug USB?»: tocca Consenti.
echo.
echo  Aspetto il telefono... (per annullare chiudi questa finestra)
"%ADB%" wait-for-device
echo  Telefono trovato: installo Morgana...
"%ADB%" install -r "%APK%"
if errorlevel 1 (
  echo.
  echo  [ERRORE] Installazione non riuscita: leggi il messaggio qui sopra.
) else (
  echo.
  echo  FATTO! Apri Morgana sul telefono e collegala con il codice del PC.
  echo  Ora puoi spegnere il Debug USB e staccare il cavo: gli aggiornamenti li fa lei da sola.
)
echo.
pause
