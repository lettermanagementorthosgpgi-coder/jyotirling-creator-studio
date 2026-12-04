@echo off
setlocal
cd /d "%~dp0"

REM Update this local Git clone before opening the dashboard.
if exist "%~dp0.git" (
    where git >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Git is required to update this Creator Studio copy.
        echo Install Git for Windows, then run this file again.
        pause
        exit /b 1
    )
    echo Checking GitHub for the latest Creator Studio files...
    git -C "%~dp0" pull --ff-only origin main
    if errorlevel 1 (
        echo.
        echo ERROR: Could not update from GitHub.
        echo Check your internet connection and GitHub sign-in, then try again.
        pause
        exit /b 1
    )
) else (
    echo NOTE: This folder is not a Git clone, so automatic updates are unavailable.
    echo Download the latest repository ZIP from GitHub to update this copy.
)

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
