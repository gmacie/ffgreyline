@echo off
REM Build FFGreyline Windows EXE
REM Run this from your activated venv

echo.
echo ========================================
echo FFGreyline EXE Builder
echo ========================================
echo.

REM Make sure pyinstaller is installed
echo Installing/updating pyinstaller...
pip install pyinstaller --quiet

echo.
echo Building EXE with Flet...
echo This may take a few minutes...
echo.

REM Build with flet pack (recommended for Flet apps)
flet pack ffgreyline.py --name FFGreyline --icon icon.ico --add-data "k2ff_spider.png;." 2>nul

REM If flet pack fails, use pyinstaller directly
if %ERRORLEVEL% NEQ 0 (
    echo Flet pack not available, using PyInstaller directly...
    pyinstaller --name=FFGreyline --onefile --windowed --icon=icon.ico --add-data "k2ff_spider.png;." ffgreyline.py
)

echo.
if exist "dist\FFGreyline.exe" (
    echo ========================================
    echo SUCCESS!
    echo ========================================
    echo.
    echo Your EXE is ready: dist\FFGreyline.exe
    echo.
    echo You can now:
    echo   1. Test it: dist\FFGreyline.exe
    echo   2. Share it with K2FF!
    echo.
) else (
    echo ========================================
    echo BUILD FAILED
    echo ========================================
    echo.
    echo Check errors above and try again.
    echo.
)

pause
