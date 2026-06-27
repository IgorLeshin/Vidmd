@echo off
cd /d "%~dp0"

for /f "tokens=2 delims='" %%v in ('findstr /r "__version__" player\version.py') do set VERSION=%%v

if "%VERSION%"=="" (
    echo Cannot read version from player\version.py
    exit /b 1
)

set TAG=v%VERSION%

git tag "%TAG%" 2>nul
if errorlevel 1 (
    echo Tag %TAG% already exists.
    exit /b 1
)

echo Creating release %TAG% ...
git push origin "%TAG%"

echo.
echo Release %TAG% triggered: https://github.com/IgorLeshin/Vidmd/releases/tag/%TAG%
