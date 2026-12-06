@echo off
cd /d "%~dp0"
"venv312\Scripts\python.exe" scripts\run_forever.py
if errorlevel 1 timeout /t 8 /nobreak >nul