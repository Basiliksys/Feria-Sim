@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"

echo ============================================
echo   Feria-Sim - Автоматичне встановлення та сетап
echo ============================================

python --version >nul 2>&1
if errorlevel 1 (
    echo [ПОМИЛКА] Python не знайдено у PATH. Встановіть Python 3.12+ з python.org.
    pause
    exit /b 1
)

echo [1/2] Встановлення пакету та прискорювачів/бібліотек зору...
python -m pip install -e ".[all]"
if errorlevel 1 (
    echo [УВАГА] Не вдалося встановити всі опціональні пакети. Пробую базову установку...
    python -m pip install -e . --no-deps
)

echo [2/2] Налаштування Tesseract OCR (ukr+eng) та стартового світу...
python -m feria_sim setup
echo.
echo Готово! Тепер ви можете запускати програму подвійним кліком по start_feria.bat.
pause
