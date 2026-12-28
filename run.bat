@echo off
REM Runs the new FFGreyline.
REM Builds its Python environment in ".venv" the first time and reuses it after.
setlocal
cd /d "%~dp0"

if exist ".venv\ready.txt" goto run

set "PY=C:\Python314\python.exe"
if not exist "%PY%" set "PY=python"

echo First run: setting up Python environment. This takes a minute or two...
"%PY%" -m venv --clear .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo ok> ".venv\ready.txt"

:run
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto fail
exit /b 0

:fail
echo.
echo Something went wrong. Copy the messages above and send them to Claude.
pause
exit /b 1
