@echo off
cd /d "%~dp0"
set "FUME_PY=%LocalAppData%\Python\pythoncore-3.15-64\python.exe"
if exist "%FUME_PY%" (
  "%FUME_PY%" monitor.py
) else (
  python monitor.py
)
if errorlevel 1 pause
