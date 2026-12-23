@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Setup gagal. Periksa pesan error di atas.
    pause
    exit /b %ERRORLEVEL%
)
echo.
pause
