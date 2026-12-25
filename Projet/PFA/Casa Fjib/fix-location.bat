@echo off
setlocal
title Casa Fjib - Localisation Windows
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\enable-windows-location.ps1"
echo.
pause
endlocal
