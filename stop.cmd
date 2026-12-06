@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo    llm-retry-proxy  STOP
echo ============================================
echo.

set FOUND=0
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8080" ^| findstr "LISTENING"') do (
    echo Stopping PID %%a ...
    taskkill /PID %%a /F >nul 2>&1
    if errorlevel 1 (
        echo   [FAIL] Cannot stop PID %%a
    ) else (
        echo   [OK] Stopped
        set FOUND=1
    )
)

if "%FOUND%"=="0" (
    echo [INFO] No process listening on port 8080.
)

echo.
pause
