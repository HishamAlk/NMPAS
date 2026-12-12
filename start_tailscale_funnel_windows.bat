@echo off
cd /d "%~dp0"
set "TAILSCALE="
where tailscale.exe >nul 2>&1
if not errorlevel 1 set "TAILSCALE=tailscale.exe"
if not defined TAILSCALE if exist "%ProgramFiles%\Tailscale\tailscale.exe" set "TAILSCALE=%ProgramFiles%\Tailscale\tailscale.exe"
if not defined TAILSCALE (
  echo Tailscale not found. Install and sign in first: https://tailscale.com/download/windows
  pause
  exit /b 1
)
echo === Enable Tailscale Funnel for the EXHIBITION server only ===
echo FIRST start start_exhibit_windows.bat ^(not start_windows.bat^).
echo This makes your guest demonstration reachable over the public Internet.
echo Funnel targets port 8766 only; local admin uses port 8765.
pause
"%TAILSCALE%" funnel --bg 8766
if errorlevel 1 (
  echo Funnel could not start. Complete any Tailscale browser approval and retry.
  pause
  exit /b 1
)
echo === Your permanent HTTPS hostname ===
"%TAILSCALE%" funnel status
echo Copy the full HTTPS base URL ^(without any secret^) to generate_fixed_qr_windows.bat.
echo IMPORTANT: the URL alone does not authorize access to the demo API.
pause
