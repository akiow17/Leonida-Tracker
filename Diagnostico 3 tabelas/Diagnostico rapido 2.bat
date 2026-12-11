@echo off
cd /d "%~dp0"
if exist "..\Interno\.venv\Scripts\python.exe" ("..\Interno\.venv\Scripts\python.exe" diag_rapido2.py) else (py -3 diag_rapido2.py)
