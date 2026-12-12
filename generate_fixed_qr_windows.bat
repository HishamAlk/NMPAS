@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run start_exhibit_windows.bat first to install dependencies.
  pause
  exit /b 1
)
if not exist results\exhibit_invitation.txt (
  echo Start start_exhibit_windows.bat at least once to create the private invitation.
  pause
  exit /b 1
)
echo Paste the FULL HTTPS Tailscale Funnel base URL; example:
echo https://your-windows-pc.your-tailnet.ts.net
set /p "FUNNEL_URL=Your HTTPS Funnel URL: "
.venv\Scripts\python.exe -m nmpas.invite --url "%FUNNEL_URL%" --out NMPAS_fixed_QR.png
if errorlevel 1 (
  echo QR not generated. Verify the URL and that Tailscale Funnel is configured.
) else (
  echo QR generated in the NMPAS folder: NMPAS_fixed_QR.png
  echo This QR remains valid after server restarts so long as hostname and private invite are unchanged.
)
pause
