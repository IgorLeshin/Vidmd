@echo off
cd /d "%~dp0"

where pyinstaller >nul 2>&1
if errorlevel 1 (
    echo PyInstaller not found. Installing...
    pip install pyinstaller
)

pyinstaller vidmd.spec --noconfirm

if errorlevel 1 (
    echo.
    echo Build FAILED.
    pause
    exit /b 1
)

echo.
echo Build complete: dist\vidmd\
echo Run: dist\vidmd\vidmd.exe
pause
