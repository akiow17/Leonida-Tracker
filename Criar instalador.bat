@echo off
cd /d "%~dp0"
title Criar instalador do Leonida Tracker
if not exist "Interno\.venv\Scripts\python.exe" (
 echo Rode o Iniciar.bat pelo menos uma vez antes.
 pause
 exit /b 1
)
"Interno\.venv\Scripts\python.exe" "Interno\Programa\gerar_instalador.py"
echo.
pause
