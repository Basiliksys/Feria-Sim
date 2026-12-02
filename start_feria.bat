@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"

echo ============================================
echo   Feria-Sim - Launching GM Web Dashboard
echo ============================================

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python was not found in PATH. Install Python 3.12+ from python.org.
    pause
    exit /b 1
)

if not exist "save\tessdata\ukr.traineddata" (
    echo First launch or missing OCR language pack - running automatic setup...
    python -m feria_sim setup --serve %*
) else (
    python -m feria_sim serve %*
)

if errorlevel 1 (
    echo.
    echo Server exited with an error.
    pause
)
