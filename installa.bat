@echo off
title Installazione di Morgana
cd /d "%~dp0"
echo.
echo  ==============================================
echo     Installazione di MORGANA
echo  ==============================================
echo.

if not exist "%~dp0morgana\app.py" (
  echo  [ATTENZIONE] Mancano i file di Morgana accanto a questo programma.
  echo  Se l'hai aperto da dentro lo zip: chiudi, tasto destro sullo zip,
  echo  "Estrai tutto...", poi doppio clic su installa.bat nella cartella estratta.
  echo.
  pause
  exit /b 1
)

rem Scaricata da internet (c'e' pacchetto.json): Morgana va nella sua cartella fissa, fuori da Download e OneDrive,
rem cosi' gli aggiornamenti automatici la trovano sempre li'
set "CASA=%LOCALAPPDATA%\Programs\Morgana"
if exist "%~dp0pacchetto.json" (
  if /i not "%~dp0"=="%CASA%\" (
    echo  Copio Morgana in %CASA% ...
    robocopy "%~dp0." "%CASA%" /E /NFL /NDL /NJH /NJS /NP >nul
    if errorlevel 8 (
      echo  [ERRORE] Non riesco a copiare i file.
      pause
      exit /b 1
    )
    call "%CASA%\installa.bat"
    exit /b
  )
)

set "PY="
py -3.11 --version >nul 2>nul
if not errorlevel 1 set "PY=py -3.11"
if not defined PY (
  py -3 --version >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  python --version >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo  Python non e' installato: serve a Morgana per funzionare ^(e' gratuito^).
  winget --version >nul 2>nul
  if errorlevel 1 goto senza_winget
  choice /c SN /m "  Lo installo adesso"
  if errorlevel 2 goto senza_winget
  winget install -e --id Python.Python.3.11 --scope user
  set "PY="
  if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python311\python.exe""
  if not defined PY (
    py -3.11 --version >nul 2>nul
    if not errorlevel 1 set "PY=py -3.11"
  )
)
if not defined PY goto senza_winget
goto python_ok

:senza_winget
echo.
echo  [ERRORE] Python non e' installato.
echo  Scaricalo da https://www.python.org/downloads/ (versione 3.11)
echo  e durante l'installazione spunta "Add python.exe to PATH". Poi riapri questo file.
echo.
pause
exit /b 1

:python_ok
echo  [1/5] Creo l'ambiente di Morgana...
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo  [ERRORE] Non riesco a creare l'ambiente Python.
  pause
  exit /b 1
)

echo  [2/5] Aggiorno pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet

echo  [3/5] Installo i componenti (qualche minuto)...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo  [ERRORE] Installazione non riuscita. Controlla la connessione e riprova.
  pause
  exit /b 1
)

echo  [4/5] Installo il riconoscimento delle voci (facoltativo)...
".venv\Scripts\python.exe" -m pip install sherpa-onnx
if errorlevel 1 echo  (Riconoscimento delle voci non installato: tutto il resto funziona lo stesso.)

echo  [5/5] Creo l'icona "Morgana" sul Desktop e nel menu Start...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0crea_collegamenti.ps1"
rem le chiavi e la memoria stanno fuori dalla cartella di Morgana (AppData\Local\Morgana): qui si creano, con il
rem collegamento "impostazioni.txt" nella cartella di Morgana
".venv\Scripts\python.exe" -c "import morgana.config" >nul 2>&1

echo.
echo  ==============================================
echo   FATTO! Ora:
echo   1. apri Morgana dall'icona sul Desktop
echo   2. le chiavi gratuite te le chiede lei (vedi GUIDA.html, passo 3)
if exist "%~dp0pacchetto.json" echo   Si aggiorna da sola: non serve riscaricarla.
echo  ==============================================
echo.
pause
