@echo off
rem ---------------------------------------------------------------
rem  RflySim balloon dataset - YOLOv5 training launcher.
rem  All real work is in TrainBalloon.ps1 (env check, install, train).
rem  Usage:  TrainBalloon.bat            (defaults, 50 epochs)
rem          TrainBalloon.bat -Epochs 100 -RunName my_run
rem ---------------------------------------------------------------
setlocal enableextensions
cd /d "%~dp0"

set "PSEXE=powershell"
where pwsh >nul 2>nul && set "PSEXE=pwsh"

%PSEXE% -NoProfile -ExecutionPolicy Bypass -File "%~dp0TrainBalloon.ps1" %*
set "RC=%errorlevel%"

echo.
echo Exit code: %RC%
pause
exit /b %RC%
