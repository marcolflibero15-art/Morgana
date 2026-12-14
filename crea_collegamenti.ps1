# Crea l'icona "Morgana" sul Desktop e nel menu Start (si avvia senza finestre nere)
$cartella = Split-Path -Parent $MyInvocation.MyCommand.Path
$shell = New-Object -ComObject WScript.Shell
$destinazioni = @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))
foreach ($dest in $destinazioni) {
    $collegamento = $shell.CreateShortcut((Join-Path $dest 'Morgana.lnk'))
    $collegamento.TargetPath = Join-Path $cartella '.venv\Scripts\pythonw.exe'
    $collegamento.Arguments = '-m morgana.app'
    $collegamento.WorkingDirectory = $cartella
    $collegamento.IconLocation = (Join-Path $cartella 'morgana\morgana.ico') + ',0'
    $collegamento.Description = 'Morgana, la tua assistente personale'
    $collegamento.Save()
    Write-Host "  Creato: $(Join-Path $dest 'Morgana.lnk')"
}
