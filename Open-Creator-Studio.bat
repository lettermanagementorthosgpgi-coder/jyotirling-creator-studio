@echo off
setlocal
cd /d "%~dp0"

REM Always serve from the folder containing this BAT file.
if not exist "%~dp0studio\dashboard.html" (
    echo ERROR: studio\dashboard.html was not found.
    echo Please keep this BAT file in the repository root folder.
    pause
    exit /b 1
)

where py >nul 2>nul
if %errorlevel%==0 (
    start "" http://127.0.0.1:8765/studio/dashboard.html
    py -3 -m http.server 8765 --bind 127.0.0.1 --directory "%~dp0"
    goto :eof
)

where python >nul 2>nul
if %errorlevel%==0 (
    start "" http://127.0.0.1:8765/studio/dashboard.html
    python -m http.server 8765 --bind 127.0.0.1 --directory "%~dp0"
    goto :eof
)

echo Python 3 is required. Install Python 3 and try again.
pause
