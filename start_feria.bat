@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"

echo ============================================
echo   Feria-Sim - Запуск веб-панелі Майстра гри
echo ============================================

python --version >nul 2>&1
if errorlevel 1 (
    echo [ПОМИЛКА] Python не знайдено у PATH. Встановіть Python 3.12+ з python.org.
    pause
    exit /b 1
)

if not exist "save\tessdata\ukr.traineddata" (
    echo Перший запуск або відсутній мовний пакет OCR - виконую автоматичне налаштування...
    python -m feria_sim setup --serve %*
) else (
    python -m feria_sim serve %*
)

if errorlevel 1 (
    echo.
    echo Сервер завершив роботу з помилкою.
    pause
)
