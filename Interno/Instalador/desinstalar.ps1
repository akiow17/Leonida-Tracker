# Desinstalador do Leonida Tracker (chamado por Configurações > Aplicativos).
# Os textos seguem o idioma do Windows: português, espanhol ou inglês (qualquer outro idioma usa inglês).
$ErrorActionPreference = 'Continue'

$idioma = try { (Get-UICulture).TwoLetterISOLanguageName } catch { 'en' }
if ($idioma -notin @('pt', 'en', 'es')) { $idioma = 'en' }
$col = @{ pt = 0; en = 1; es = 2 }[$idioma]
$TXT = @{
    Titulo    = @('Desinstalar o Leonida Tracker', 'Uninstall Leonida Tracker', 'Desinstalar Leonida Tracker')
    Pasta     = @('Pasta: {0}', 'Folder: {0}', 'Carpeta: {0}')
    Certeza   = @('Tem certeza? (S/N)', 'Are you sure? (Y/N)', '¿Seguro? (S/N)')
    Manter    = @('Guardar suas marcações de coletados (pasta Dados) para uma futura reinstalação? (S/N)', 'Keep your collected marks (Dados folder) for a future reinstall? (Y/N)', '¿Guardar tus marcas de coleccionables (carpeta Dados) para una futura reinstalación? (S/N)')
    Mantido   = @('Removido. Suas marcações ficaram em {0}\Dados.', 'Removed. Your marks were kept in {0}\Dados.', 'Eliminado. Tus marcas quedaron en {0}\Dados.')
    Removido  = @('Leonida Tracker removido.', 'Leonida Tracker removed.', 'Leonida Tracker eliminado.')
    Enter     = @('Aperte Enter para fechar', 'Press Enter to close', 'Pulsa Enter para cerrar')
}
function T([string]$k) { $TXT[$k][$col] }
$SIM = '^[sSyY]'

try { $Host.UI.RawUI.WindowTitle = (T Titulo) } catch {}
$destino = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

Write-Host (T Titulo) -ForegroundColor Cyan
Write-Host ((T Pasta) -f $destino)
$r = Read-Host (T Certeza)
if ($r -notmatch $SIM) { exit 0 }
$manter = Read-Host (T Manter)
$manterDados = $manter -match $SIM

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
    Write-Host ((T Mantido) -f $destino) -ForegroundColor Green
} else {
    Set-Location $env:TEMP
    Remove-Item $destino -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host (T Removido) -ForegroundColor Green
}
Read-Host (T Enter) | Out-Null
