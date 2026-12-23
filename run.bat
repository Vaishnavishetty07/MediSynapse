@echo off
rem One-step start for Windows: double-click this file
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3 is not installed. Get it from https://www.python.org/downloads/ & pause & exit /b 1)
if not exist venv (
  echo Setting up (first run only, about a minute)...
  python -m venv venv
  venv\Scripts\python -m pip install --quiet --upgrade pip
  venv\Scripts\pip install --quiet -r requirements.txt
)
echo.
echo Starting MediSynapse. Open http://localhost:8080 in your browser.
echo Close this window to stop it.
echo.
venv\Scripts\python app.py
pause
