@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Morgana non e' ancora installata: avvio l'installazione...
  call installa.bat
)
start "" ".venv\Scripts\pythonw.exe" -m morgana.app
