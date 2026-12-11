@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% --version
if errorlevel 1 (
 echo Instale Python 3.10 ou superior em https://www.python.org/downloads/windows/ e marque Add Python to PATH.
 pause
 exit /b 1
)
if not exist "Interno\.venv\Scripts\python.exe" (
 %PY% -m venv "Interno\.venv"
 if errorlevel 1 goto fail
)
"Interno\.venv\Scripts\python.exe" -c "import cryptography, lz4.block, PIL, webview" >nul 2>nul
if errorlevel 1 (
 "Interno\.venv\Scripts\python.exe" -m pip install -r "Interno\requirements.txt"
 if errorlevel 1 goto fail
)
rem Atalho "Leonida Tracker": abre o mapa numa janela propria, sem esta tela preta.
if not exist "Leonida Tracker.lnk" (
 "Interno\.venv\Scripts\python.exe" "Interno\Programa\criar_atalho.py" --area-de-trabalho
 echo.
 echo Pronto! Da proxima vez abra pelo atalho "Leonida Tracker" ^(nesta pasta ou na Area de Trabalho^),
 echo que abre direto, sem esta tela preta.
 timeout /t 6 >nul
)
start "" "Interno\.venv\Scripts\pythonw.exe" "Interno\Programa\tracker.py" --memoria --janela
exit /b 0
:fail
echo Erro ao iniciar. Envie o texto desta janela para diagnostico.
pause
exit /b 1
