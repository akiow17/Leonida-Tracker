# Desinstalador do Leonida Tracker (chamado por Configurações > Aplicativos).
$ErrorActionPreference = 'Continue'
try { $Host.UI.RawUI.WindowTitle = 'Desinstalar Leonida Tracker' } catch {}
$destino = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

Write-Host 'Desinstalar o Leonida Tracker' -ForegroundColor Cyan
Write-Host "Pasta: $destino"
$r = Read-Host 'Tem certeza? (S/N)'
if ($r -notmatch '^[sS]') { exit 0 }
$manter = Read-Host 'Guardar suas marcações de coletados (pasta Dados) para uma futura reinstalação? (S/N)'
$manterDados = $manter -match '^[sS]'

Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*$destino*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 500

foreach ($a in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Leonida Tracker.lnk'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'Leonida Tracker.lnk'))) {
    Remove-Item $a -Force -ErrorAction SilentlyContinue
}
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\LeonidaTracker' -Recurse -Force -ErrorAction SilentlyContinue

if ($manterDados) {
    Get-ChildItem $destino -Force | Where-Object { $_.Name -ne 'Dados' } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item (Join-Path $destino 'Dados\tiles'), (Join-Path $destino 'Dados\janela') -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Removido. Suas marcações ficaram em $destino\Dados." -ForegroundColor Green
} else {
    Set-Location $env:TEMP
    Remove-Item $destino -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host 'Leonida Tracker removido.' -ForegroundColor Green
}
Read-Host 'Aperte Enter para fechar' | Out-Null
