@echo off
setlocal
cd /d "%~dp0..\.."
if not exist "Interno\.venv\Scripts\pythonw.exe" (
 echo Abra o Leonida Tracker pelo menos uma vez antes ^(Iniciar.bat^), para preparar o Python.
 pause
 exit /b 1
)
rem O jeito normal agora e o botao "Minimapa" dentro do mapa. Este arquivo abre o minimapa sem console.
start "" "Interno\.venv\Scripts\pythonw.exe" "Interno\Programa\overlay.py"
exit /b 0
