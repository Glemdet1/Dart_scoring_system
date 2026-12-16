@echo off
cd /d "%~dp0"
title Dartcounter kalibrering
py dartboard_calibrate.py %*
echo.
pause
