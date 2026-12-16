@echo off
cd /d "%~dp0"
title Dartcounter calibration (classic window)
echo Tip: it is easier to calibrate in the browser. Start the program and open /calibrate.
echo.
py -m dartcounter.calibrate_cli %*
echo.
pause
