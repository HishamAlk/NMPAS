@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 (
    echo Install Python 3.12 with the Windows launcher, then try again.
    pause
    exit /b 1
  )
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  pause
  exit /b 1
)
echo Open http://127.0.0.1:8765 in your browser after the server starts.
.venv\Scripts\python.exe -m nmpas.server
pause
