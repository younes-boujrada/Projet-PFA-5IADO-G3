@echo off
setlocal
title Casa Fjib
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" (
  echo.
  echo Casa Fjib n'a pas pu demarrer, code %EXITCODE%.
  pause
)
endlocal & exit /b %EXITCODE%
