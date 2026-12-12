@echo off
rem Instalador do Leonida Tracker: copia o programa, prepara o Python e cria os atalhos.
title Instalador do Leonida Tracker
if not exist "%~dp0app\Interno\Instalador\instalar.ps1" (
 echo Extraia o ZIP inteiro numa pasta antes de instalar ^(botao direito no ZIP ^> Extrair tudo^).
 echo Extract the whole ZIP to a folder before installing ^(right-click the ZIP ^> Extract All^).
 echo Extrae el ZIP completo en una carpeta antes de instalar ^(clic derecho en el ZIP ^> Extraer todo^).
 pause
 exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\Interno\Instalador\instalar.ps1"
exit /b %errorlevel%
