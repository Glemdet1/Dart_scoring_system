@echo off
cd /d "%~dp0"
title Dartcounter
py dartscorer.py %*
echo.
echo Programmet er lukket. Tryk en tast for at lukke vinduet.
pause >nul
