@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  start "" http://127.0.0.1:8765/studio/dashboard.html
  py -3 -m http.server 8765 --bind 127.0.0.1
  goto :eof
)
where python >nul 2>nul
if %errorlevel%==0 (
  start "" http://127.0.0.1:8765/studio/dashboard.html
  python -m http.server 8765
  goto :eof
)
echo Python 3 is required. Install Python 3 and try again.
pause
