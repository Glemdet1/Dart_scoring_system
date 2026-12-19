@echo off
rem Makes "Dartcounter program\Dartcounter.exe" from the source code. Run this again after changing the code.
rem Your calibration in that folder is kept.
setlocal
cd /d "%~dp0"
title Build Dartcounter
set "OUT=%CD%\Dartcounter program"
if not defined BUILD_PY (
    if not exist build\venv\Scripts\python.exe py -m venv build\venv || goto :fail
    build\venv\Scripts\python.exe -m pip install -q -r app\requirements-app.txt || goto :fail
    set "BUILD_PY=build\venv\Scripts\python.exe"
)
"%BUILD_PY%" -m PyInstaller --noconfirm --clean --windowed --onedir --name Dartcounter ^
    --icon "%CD%\app\dartcounter.ico" --distpath build\dist --workpath build\work --specpath build ^
    --paths "%CD%" --hidden-import onnxruntime --exclude-module tkinter --exclude-module PIL ^
    --add-data "%CD%\web;web" --add-data "%CD%\helpers;helpers" --add-data "%CD%\models;models" ^
    app\Dartcounter.pyw || goto :fail
robocopy build\dist\Dartcounter\_internal "%OUT%\_internal" /MIR /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :fail
copy /y build\dist\Dartcounter\Dartcounter.exe "%OUT%\" >nul || goto :fail
if not exist "%OUT%\calibration.json" if exist calibration.json copy calibration.json "%OUT%\" >nul
if not exist "%OUT%\empty_board.png" if exist empty_board.png copy empty_board.png "%OUT%\" >nul
echo.
echo Done: %OUT%\Dartcounter.exe
if not defined NOPAUSE pause
exit /b 0
:fail
echo.
echo The build failed (see above). Is Dartcounter still open? Close it and try again.
if not defined NOPAUSE pause
exit /b 1