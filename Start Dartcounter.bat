@echo off
cd /d "%~dp0"
title Dartcounter
py -m dartcounter %*
echo.
echo The program has closed. Press any key to close this window.
pause >nul
