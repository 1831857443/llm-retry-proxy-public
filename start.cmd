@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo    llm-retry-proxy  START
echo ============================================
echo.

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8080" ^| findstr "LISTENING"') do (
    echo [WARN] Port 8080 already in use by PID %%a
    echo        Service may already be running. Run stop.cmd first.
    echo.
    pause
    exit /b 0
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] venv not found: .venv\Scripts\python.exe
    echo.
    pause
    exit /b 1
)

echo Starting... close this window to stop.
echo Panel: http://127.0.0.1:8080/stats
echo.

".venv\Scripts\python.exe" main.py

echo.
echo [Service stopped]
pause
