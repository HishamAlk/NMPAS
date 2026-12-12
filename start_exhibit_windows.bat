@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 (
    echo Install Python 3.12 first.
    pause
    exit /b 1
  )
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  pause
  exit /b 1
)
echo === NMPAS PWA EXHIBITION MODE ===
echo Keep this window open. Public guest server uses port 8766 (local administration uses port 8765).
echo Upload/deletion/acknowledgement are disabled for every user in exhibition mode.
echo Your invite is saved across restarts. Share QR only with intended guests.
.venv\Scripts\python.exe -m nmpas.server --exhibit --port 8766
pause
