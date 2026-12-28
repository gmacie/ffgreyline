@echo off
REM Builds dist\FFGreyline\FFGreyline.exe, which runs without Python.
setlocal
cd /d "%~dp0"

set "PY=C:\Python314\python.exe"
if not exist "%PY%" set "PY=python"

if exist ".venv-build\ready.txt" goto build
echo Setting up the build tools. This takes a few minutes the first time...
"%PY%" -m venv --clear .venv-build
if errorlevel 1 goto fail
".venv-build\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto fail
echo ok> ".venv-build\ready.txt"

:build
echo Building FFGreyline.exe...
set "PYTHONUTF8=1"
for /f %%v in ('".venv-build\Scripts\python.exe" -c "import engine; print(engine.__version__)"') do set "VER=%%v"
if exist "build\out\FFGreyline.exe" del "build\out\FFGreyline.exe"
".venv-build\Scripts\flet.exe" pack main.py --name FFGreyline --icon assets\icon.ico --distpath build\out --add-data "assets;assets" --product-name FFGreyline --file-description FFGreyline --product-version %VER% --file-version %VER%.0 --company-name N4LR --copyright "N4LR" -y
if errorlevel 1 goto fail
if not exist "build\out\FFGreyline.exe" goto fail

if not exist "dist\FFGreyline" mkdir "dist\FFGreyline"
copy /y "build\out\FFGreyline.exe" "dist\FFGreyline\FFGreyline.exe" >nul
if errorlevel 1 goto busy
echo.
echo Done: dist\FFGreyline\FFGreyline.exe
explorer "dist\FFGreyline"
pause
exit /b 0

:busy
echo.
echo The new .exe was built, but the old one is still running. Close FFGreyline and try again.
pause
exit /b 1

:fail
echo.
echo The build didn't finish. Copy the messages above and send them to Claude.
pause
exit /b 1
