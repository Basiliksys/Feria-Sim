@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"

echo ============================================
echo   Feria-Sim - Automatic Install ^& Setup
echo ============================================

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python was not found in PATH. Install Python 3.12+ from python.org.
    pause
    exit /b 1
)

echo [1/2] Installing package and optional vision/speed dependencies...
python -m pip install -e ".[all]"
if errorlevel 1 (
    echo [WARN] Could not install all optional packages. Falling back to core install...
    python -m pip install -e . --no-deps
)

echo [2/2] Setting up Tesseract OCR (ukr+eng) and starter world...
python -m feria_sim setup
echo.
echo Done! You can now double-click start_feria.bat to launch Feria-Sim.
pause
