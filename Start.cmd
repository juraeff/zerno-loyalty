@echo off
cd /d "%~dp0"
set "PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import cryptography,reportlab" 2>nul
if errorlevel 1 (
 echo Python 3.11+ required. Run: python -m pip install -r requirements.txt
 pause
 exit /b 1
)
if /I "%1"=="test" (
 "%PY%" tests.py
) else (
 "%PY%" server.py
)
pause