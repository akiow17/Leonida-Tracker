# Instalador do Leonida Tracker.
# Copia o programa para AppData\Local\Programs\Leonida Tracker, prepara o Python, cria os atalhos
# (Área de Trabalho e Menu Iniciar) e registra o desinstalador em "Aplicativos instalados".
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { $Host.UI.RawUI.WindowTitle = 'Instalador do Leonida Tracker' } catch {}

$app = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$destino = Join-Path $env:LOCALAPPDATA 'Programs\Leonida Tracker'
$pythonUrl = 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe'

function Passo($t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "    $t" -ForegroundColor Green }
function Info($t) { Write-Host "    $t" }
function Falhar($t) {
    Write-Host ''
    Write-Host "ERRO: $t" -ForegroundColor Red
    Write-Host ''
    Read-Host 'Aperte Enter para fechar' | Out-Null
    exit 1
}
# Qualquer erro inesperado tambem para com mensagem, em vez de fechar a janela sem explicar.
trap { Falhar ("Erro inesperado: " + $_.Exception.Message) }

Write-Host '============================================' -ForegroundColor Cyan
Write-Host '        Instalador do Leonida Tracker' -ForegroundColor Cyan
Write-Host '============================================' -ForegroundColor Cyan
Info "Vai instalar em: $destino"

if (-not (Test-Path (Join-Path $app 'Interno\Programa\tracker.py'))) {
    Falhar 'Arquivos do instalador incompletos. Extraia o ZIP inteiro numa pasta e rode o instalador de novo.'
}
if (-not [Environment]::Is64BitOperatingSystem) { Falhar 'O Leonida Tracker precisa do Windows de 64 bits.' }
$versao = '?'
$m = Select-String -Path (Join-Path $app 'Interno\Programa\tracker.py') -Pattern '^VERSION="([^"]+)"' | Select-Object -First 1
if ($m) { $versao = $m.Matches[0].Groups[1].Value }
Info "Versão: $versao"

# ---------------------------------------------------------------- Tracker aberto?
function ProcessosDoTracker {
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and ($_.CommandLine -like '*tracker.py*' -or $_.CommandLine -like '*overlay.py*') -and $_.CommandLine -like '*Leonida Tracker*' }
}
if (ProcessosDoTracker) {
    Write-Host ''
    Write-Host 'O Leonida Tracker está aberto. Feche a janela do mapa e aperte Enter para continuar.' -ForegroundColor Yellow
    Read-Host | Out-Null
    if (ProcessosDoTracker) { Falhar 'O Leonida Tracker ainda está aberto. Feche a janela do mapa e rode o instalador de novo.' }
}

# ---------------------------------------------------------------- Python
Passo 'Procurando o Python (3.10 ou mais novo, 64 bits)'
function TestarPython([string]$exe, [string[]]$antes) {
    try {
        $saida = & $exe @antes -c "import sys,struct;print(sys.version_info[0]*100+sys.version_info[1], struct.calcsize('P')*8, sys.executable)" 2> $null
        if ($LASTEXITCODE -ne 0 -or -not $saida) { return $null }
        $p = ($saida | Select-Object -Last 1).Trim() -split ' ', 3
        if ([int]$p[0] -ge 310 -and [int]$p[1] -eq 64 -and $p[2] -notlike '*WindowsApps*') { return [pscustomobject]@{ Ver = [int]$p[0]; Exe = $p[2] } }
    } catch {}
    return $null
}
function AcharPython {
    $achados = @()
    if (Get-Command 'py' -ErrorAction SilentlyContinue) { $r = TestarPython 'py' @('-3'); if ($r) { $achados += $r } }
    if (Get-Command 'python' -ErrorAction SilentlyContinue) { $r = TestarPython 'python' @(); if ($r) { $achados += $r } }
    foreach ($base in @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles")) {
        if (Test-Path $base) {
            Get-ChildItem $base -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue | ForEach-Object {
                $exe = Join-Path $_.FullName 'python.exe'
                if (Test-Path $exe) { $r = TestarPython $exe @(); if ($r) { $achados += $r } }
            }
        }
    }
    return $achados | Sort-Object Ver -Descending | Select-Object -First 1
}
$py = AcharPython
if (-not $py) {
    Info 'Python não encontrado. Baixando o Python oficial (python.org)...'
    $instPy = Join-Path $env:TEMP 'python-instalador-leonida.exe'
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $pythonUrl -OutFile $instPy -UseBasicParsing -ErrorAction Stop
    } catch { Falhar "Não foi possível baixar o Python. Confira a internet e tente de novo.`n($($_.Exception.Message))" }
    Info 'Instalando o Python (só para este usuário; pode levar um ou dois minutos)...'
    $p = Start-Process -FilePath $instPy -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=0', 'Include_test=0', 'Include_doc=0', 'Include_launcher=1', 'Include_tcltk=1' -Wait -PassThru
    Remove-Item $instPy -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0) { Falhar "A instalação do Python falhou (código $($p.ExitCode))." }
    $py = AcharPython
    if (-not $py) { Falhar 'O Python foi instalado, mas não foi encontrado. Reinicie o computador e rode o instalador de novo.' }
}
Ok "Python encontrado: $($py.Exe)"

# ---------------------------------------------------------------- Arquivos
Passo 'Copiando os arquivos do Leonida Tracker'
New-Item -ItemType Directory -Force -Path $destino | Out-Null
# robocopy nao apaga nada que ja exista no destino: marcacoes e configuracoes de quem ja usava ficam.
& robocopy $app $destino /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Falhar "Não foi possível copiar os arquivos (robocopy $LASTEXITCODE)." }
Ok 'Arquivos copiados.'

# ---------------------------------------------------------------- Ambiente Python
Passo 'Preparando o Python do Tracker (baixa os componentes; pode levar alguns minutos)'
$venv = Join-Path $destino 'Interno\.venv'
$vpy = Join-Path $venv 'Scripts\python.exe'
$vpyw = Join-Path $venv 'Scripts\pythonw.exe'
if (-not (Test-Path $vpy)) {
    & $py.Exe -m venv $venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $vpy)) { Falhar 'Não foi possível criar o ambiente do Python.' }
}
& $vpy -m pip install --disable-pip-version-check -q -r (Join-Path $destino 'Interno\requirements.txt')
if ($LASTEXITCODE -ne 0) { Falhar 'Não foi possível instalar os componentes do Python. Confira a internet e tente de novo.' }
& $vpy -c "import cryptography, lz4.block, PIL, webview, tkinter" *> $null
if ($LASTEXITCODE -ne 0) { Falhar 'Os componentes do Python não ficaram completos. Rode o instalador de novo.' }
Ok 'Pronto.'

# ---------------------------------------------------------------- Atalhos
Passo 'Criando os atalhos'
$sh = New-Object -ComObject WScript.Shell
$icone = Join-Path $destino 'Interno\Mapa\leonida.ico'
$tracker = Join-Path $destino 'Interno\Programa\tracker.py'
function Atalho([string]$arquivo) {
    $s = $sh.CreateShortcut($arquivo)
    $s.TargetPath = $vpyw
    $s.Arguments = "`"$tracker`" --memoria --janela"
    $s.WorkingDirectory = $destino
    $s.IconLocation = "$icone,0"
    $s.Description = 'Leonida Tracker - mapa de colecionáveis'
    $s.Save()
}
$atalhoDesktop = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Leonida Tracker.lnk'
$atalhoMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Leonida Tracker.lnk'
Atalho $atalhoDesktop; Ok 'Área de Trabalho'
Atalho $atalhoMenu; Ok 'Menu Iniciar'
Atalho (Join-Path $destino 'Leonida Tracker.lnk')

# ---------------------------------------------------------------- Desinstalador
$chave = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\LeonidaTracker'
$desinst = Join-Path $destino 'Interno\Instalador\desinstalar.ps1'
New-Item -Path $chave -Force | Out-Null
$tamanhoKb = [int]((Get-ChildItem $destino -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1KB)
$valores = @{
    DisplayName = 'Leonida Tracker'; DisplayVersion = $versao; Publisher = 'Leonida Tracker'
    DisplayIcon = $icone; InstallLocation = $destino
    UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$desinst`""
}
foreach ($k in $valores.Keys) { New-ItemProperty -Path $chave -Name $k -Value $valores[$k] -PropertyType String -Force | Out-Null }
foreach ($k in @('NoModify', 'NoRepair')) { New-ItemProperty -Path $chave -Name $k -Value 1 -PropertyType DWord -Force | Out-Null }
New-ItemProperty -Path $chave -Name 'EstimatedSize' -Value $tamanhoKb -PropertyType DWord -Force | Out-Null
Ok 'Desinstalador registrado em Configurações > Aplicativos.'

Write-Host ''
Write-Host '============================================' -ForegroundColor Green
Write-Host '   Leonida Tracker instalado com sucesso!' -ForegroundColor Green
Write-Host '============================================' -ForegroundColor Green
Info 'Abra pelo atalho "Leonida Tracker" na Área de Trabalho ou no Menu Iniciar.'
$r = Read-Host 'Abrir agora? (S/N)'
if ($r -match '^[sS]') { Start-Process -FilePath $vpyw -ArgumentList "`"$tracker`"", '--memoria', '--janela' -WorkingDirectory $destino }
