# Instalador do Leonida Tracker.
# Copia o programa para AppData\Local\Programs\Leonida Tracker, prepara o Python, cria os atalhos
# (Área de Trabalho e Menu Iniciar) e registra o desinstalador em "Aplicativos instalados".
# Os textos seguem o idioma do Windows: português, espanhol ou inglês (qualquer outro idioma usa inglês).
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

# ---------------------------------------------------------------- Idioma
$idioma = try { (Get-UICulture).TwoLetterISOLanguageName } catch { 'en' }
if ($idioma -notin @('pt', 'en', 'es')) { $idioma = 'en' }
$col = @{ pt = 0; en = 1; es = 2 }[$idioma]
$TXT = @{
    Titulo        = @('Instalador do Leonida Tracker', 'Leonida Tracker Installer', 'Instalador de Leonida Tracker')
    Enter         = @('Aperte Enter para fechar', 'Press Enter to close', 'Pulsa Enter para cerrar')
    Erro          = @('ERRO', 'ERROR', 'ERROR')
    Inesperado    = @('Erro inesperado: {0}', 'Unexpected error: {0}', 'Error inesperado: {0}')
    VaiInstalar   = @('Vai instalar em: {0}', 'Installing to: {0}', 'Se instalará en: {0}')
    Incompleto    = @('Arquivos do instalador incompletos. Extraia o ZIP inteiro numa pasta e rode o instalador de novo.', 'The installer files are incomplete. Extract the whole ZIP to a folder and run the installer again.', 'Faltan archivos del instalador. Extrae el ZIP completo en una carpeta y vuelve a ejecutar el instalador.')
    Precisa64     = @('O Leonida Tracker precisa do Windows de 64 bits.', 'Leonida Tracker needs 64-bit Windows.', 'Leonida Tracker necesita Windows de 64 bits.')
    Versao        = @('Versão: {0}', 'Version: {0}', 'Versión: {0}')
    Aberto        = @('O Leonida Tracker está aberto. Feche a janela do mapa e aperte Enter para continuar.', 'Leonida Tracker is open. Close the map window and press Enter to continue.', 'Leonida Tracker está abierto. Cierra la ventana del mapa y pulsa Enter para continuar.')
    AindaAberto   = @('O Leonida Tracker ainda está aberto. Feche a janela do mapa e rode o instalador de novo.', 'Leonida Tracker is still open. Close the map window and run the installer again.', 'Leonida Tracker sigue abierto. Cierra la ventana del mapa y vuelve a ejecutar el instalador.')
    ProcPython    = @('Procurando o Python (3.10 ou mais novo, 64 bits)', 'Looking for Python (3.10 or newer, 64-bit)', 'Buscando Python (3.10 o más reciente, 64 bits)')
    BaixandoPy    = @('Python não encontrado. Baixando o Python oficial (python.org)...', 'Python not found. Downloading the official Python (python.org)...', 'No se encontró Python. Descargando el Python oficial (python.org)...')
    FalhaBaixarPy = @("Não foi possível baixar o Python. Confira a internet e tente de novo.`n({0})", "Couldn't download Python. Check your internet connection and try again.`n({0})", "No se pudo descargar Python. Revisa la conexión a internet e inténtalo de nuevo.`n({0})")
    InstalandoPy  = @('Instalando o Python (só para este usuário; pode levar um ou dois minutos)...', 'Installing Python (for this user only; it can take a minute or two)...', 'Instalando Python (solo para este usuario; puede tardar uno o dos minutos)...')
    FalhaPy       = @('A instalação do Python falhou (código {0}).', 'The Python installation failed (code {0}).', 'La instalación de Python falló (código {0}).')
    PySumiu       = @('O Python foi instalado, mas não foi encontrado. Reinicie o computador e rode o instalador de novo.', 'Python was installed but could not be found. Restart the computer and run the installer again.', 'Python se instaló, pero no se encontró. Reinicia el equipo y vuelve a ejecutar el instalador.')
    PyOk          = @('Python encontrado: {0}', 'Python found: {0}', 'Python encontrado: {0}')
    Copiando      = @('Copiando os arquivos do Leonida Tracker', 'Copying the Leonida Tracker files', 'Copiando los archivos de Leonida Tracker')
    FalhaCopiar   = @('Não foi possível copiar os arquivos (robocopy {0}).', "Couldn't copy the files (robocopy {0}).", 'No se pudieron copiar los archivos (robocopy {0}).')
    Copiados      = @('Arquivos copiados.', 'Files copied.', 'Archivos copiados.')
    Preparando    = @('Preparando o Python do Tracker (baixa os componentes; pode levar alguns minutos)', "Setting up the Tracker's Python (downloads its components; it can take a few minutes)", 'Preparando el Python del Tracker (descarga los componentes; puede tardar unos minutos)')
    FalhaVenv     = @('Não foi possível criar o ambiente do Python.', "Couldn't create the Python environment.", 'No se pudo crear el entorno de Python.')
    FalhaPip      = @('Não foi possível instalar os componentes do Python. Confira a internet e tente de novo.', "Couldn't install the Python components. Check your internet connection and try again.", 'No se pudieron instalar los componentes de Python. Revisa la conexión a internet e inténtalo de nuevo.')
    Incompletos   = @('Os componentes do Python não ficaram completos. Rode o instalador de novo.', "The Python components weren't fully installed. Run the installer again.", 'Los componentes de Python no quedaron completos. Vuelve a ejecutar el instalador.')
    Pronto        = @('Pronto.', 'Done.', 'Listo.')
    Atalhos       = @('Criando os atalhos', 'Creating the shortcuts', 'Creando los accesos directos')
    AtalhoDesc    = @('Leonida Tracker - mapa de colecionáveis', 'Leonida Tracker - collectibles map', 'Leonida Tracker - mapa de coleccionables')
    AreaTrabalho  = @('Área de Trabalho', 'Desktop', 'Escritorio')
    MenuIniciar   = @('Menu Iniciar', 'Start menu', 'Menú Inicio')
    Registrado    = @('Desinstalador registrado em Configurações > Aplicativos.', 'Uninstaller registered in Settings > Apps.', 'Desinstalador registrado en Configuración > Aplicaciones.')
    Sucesso       = @('   Leonida Tracker instalado com sucesso!', '   Leonida Tracker installed successfully!', '   ¡Leonida Tracker se instaló correctamente!')
    ComoAbrir     = @('Abra pelo atalho "Leonida Tracker" na Área de Trabalho ou no Menu Iniciar.', 'Open it from the "Leonida Tracker" shortcut on the Desktop or in the Start menu.', 'Ábrelo con el acceso directo "Leonida Tracker" del Escritorio o del menú Inicio.')
    AbrirAgora    = @('Abrir agora? (S/N)', 'Open it now? (Y/N)', '¿Abrirlo ahora? (S/N)')
}
function T([string]$k) { $TXT[$k][$col] }
$SIM = '^[sSyY]'

try { $Host.UI.RawUI.WindowTitle = (T Titulo) } catch {}

$app = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$destino = Join-Path $env:LOCALAPPDATA 'Programs\Leonida Tracker'
$pythonUrl = 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe'

function Passo($t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "    $t" -ForegroundColor Green }
function Info($t) { Write-Host "    $t" }
function Falhar($t) {
    Write-Host ''
    Write-Host "$(T Erro): $t" -ForegroundColor Red
    Write-Host ''
    Read-Host (T Enter) | Out-Null
    exit 1
}
# Qualquer erro inesperado tambem para com mensagem, em vez de fechar a janela sem explicar.
trap { Falhar ((T Inesperado) -f $_.Exception.Message) }

Write-Host '============================================' -ForegroundColor Cyan
Write-Host ('        ' + (T Titulo)) -ForegroundColor Cyan
Write-Host '============================================' -ForegroundColor Cyan
Info ((T VaiInstalar) -f $destino)

if (-not (Test-Path (Join-Path $app 'Interno\Programa\tracker.py'))) { Falhar (T Incompleto) }
if (-not [Environment]::Is64BitOperatingSystem) { Falhar (T Precisa64) }
$versao = '?'
$m = Select-String -Path (Join-Path $app 'Interno\Programa\tracker.py') -Pattern '^VERSION="([^"]+)"' | Select-Object -First 1
if ($m) { $versao = $m.Matches[0].Groups[1].Value }
Info ((T Versao) -f $versao)

# ---------------------------------------------------------------- Tracker aberto?
function ProcessosDoTracker {
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and ($_.CommandLine -like '*tracker.py*' -or $_.CommandLine -like '*overlay.py*') -and $_.CommandLine -like '*Leonida Tracker*' }
}
if (ProcessosDoTracker) {
    Write-Host ''
    Write-Host (T Aberto) -ForegroundColor Yellow
    Read-Host | Out-Null
    if (ProcessosDoTracker) { Falhar (T AindaAberto) }
}

# ---------------------------------------------------------------- Python
Passo (T ProcPython)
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
    Info (T BaixandoPy)
    $instPy = Join-Path $env:TEMP 'python-instalador-leonida.exe'
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $pythonUrl -OutFile $instPy -UseBasicParsing -ErrorAction Stop
    } catch { Falhar ((T FalhaBaixarPy) -f $_.Exception.Message) }
    Info (T InstalandoPy)
    $p = Start-Process -FilePath $instPy -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=0', 'Include_test=0', 'Include_doc=0', 'Include_launcher=1', 'Include_tcltk=1' -Wait -PassThru
    Remove-Item $instPy -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0) { Falhar ((T FalhaPy) -f $p.ExitCode) }
    $py = AcharPython
    if (-not $py) { Falhar (T PySumiu) }
}
Ok ((T PyOk) -f $py.Exe)

# ---------------------------------------------------------------- Arquivos
Passo (T Copiando)
New-Item -ItemType Directory -Force -Path $destino | Out-Null
# robocopy nao apaga nada que ja exista no destino: marcacoes e configuracoes de quem ja usava ficam.
& robocopy $app $destino /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Falhar ((T FalhaCopiar) -f $LASTEXITCODE) }
Ok (T Copiados)

# ---------------------------------------------------------------- Ambiente Python
Passo (T Preparando)
$venv = Join-Path $destino 'Interno\.venv'
$vpy = Join-Path $venv 'Scripts\python.exe'
$vpyw = Join-Path $venv 'Scripts\pythonw.exe'
if (-not (Test-Path $vpy)) {
    & $py.Exe -m venv $venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $vpy)) { Falhar (T FalhaVenv) }
}
& $vpy -m pip install --disable-pip-version-check -q -r (Join-Path $destino 'Interno\requirements.txt')
if ($LASTEXITCODE -ne 0) { Falhar (T FalhaPip) }
& $vpy -c "import cryptography, lz4.block, PIL, webview, tkinter" *> $null
if ($LASTEXITCODE -ne 0) { Falhar (T Incompletos) }
Ok (T Pronto)

# ---------------------------------------------------------------- Atalhos
Passo (T Atalhos)
$sh = New-Object -ComObject WScript.Shell
$icone = Join-Path $destino 'Interno\Mapa\leonida.ico'
$tracker = Join-Path $destino 'Interno\Programa\tracker.py'
function Atalho([string]$arquivo) {
    $s = $sh.CreateShortcut($arquivo)
    $s.TargetPath = $vpyw
    $s.Arguments = "`"$tracker`" --memoria --janela"
    $s.WorkingDirectory = $destino
    $s.IconLocation = "$icone,0"
    $s.Description = (T AtalhoDesc)
    $s.Save()
}
$atalhoDesktop = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Leonida Tracker.lnk'
$atalhoMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Leonida Tracker.lnk'
Atalho $atalhoDesktop; Ok (T AreaTrabalho)
Atalho $atalhoMenu; Ok (T MenuIniciar)
Atalho (Join-Path $destino 'Leonida Tracker.lnk')
# Mesma identidade da janela do mapa: o Windows junta a janela aberta com o atalho fixado (ícone do Leonida, não do Python).
& $vpy (Join-Path $destino 'Interno\Programa\identidade_windows.py') $atalhoDesktop $atalhoMenu (Join-Path $destino 'Leonida Tracker.lnk') | Out-Null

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
Ok (T Registrado)

Write-Host ''
Write-Host '============================================' -ForegroundColor Green
Write-Host (T Sucesso) -ForegroundColor Green
Write-Host '============================================' -ForegroundColor Green
Info (T ComoAbrir)
$r = Read-Host (T AbrirAgora)
if ($r -match $SIM) { Start-Process -FilePath $vpyw -ArgumentList "`"$tracker`"", '--memoria', '--janela' -WorkingDirectory $destino }
