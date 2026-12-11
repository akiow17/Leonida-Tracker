@echo off
rem Instalador do Leonida Tracker: copia o programa, prepara o Python e cria os atalhos.
title Instalador do Leonida Tracker
if not exist "%~dp0app\Interno\Instalador\instalar.ps1" (
 echo Extraia o ZIP inteiro numa pasta antes de instalar ^(botao direito no ZIP ^> Extrair tudo^).
 pause
 exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\Interno\Instalador\instalar.ps1"
exit /b %errorlevel%
