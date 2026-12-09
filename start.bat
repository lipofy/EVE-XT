@echo off
REM Startet die Schneiden-Kalkulation aus dem Quellcode (Python 3.11+ muss installiert sein).
cd /d "%~dp0"
if not exist .venv (
  echo Erstinstallation ...
  py -3 -m venv .venv || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
)
start "" .venv\Scripts\pythonw -m eve_xt %*
