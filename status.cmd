@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo    llm-retry-proxy  STATUS
echo ============================================
echo.

set FOUND=0
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8080" ^| findstr "LISTENING"') do (
    set FOUND=1
    echo [RUNNING] PID %%a on 127.0.0.1:8080
)

if "%FOUND%"=="0" (
    echo [STOPPED]
    echo.
    pause
    exit /b 0
)

echo.
echo Probing...
curl -s -o nul -w "  /v1/models  -> Provider FTP %%{http_code}\n" http://127.0.0.1:8080/v1/models
curl -s -o nul -w "  /stats       -> Provider FTP %%{http_code}\n" http://127.0.0.1:8080/stats

echo.
echo Panels:
echo   Stats   http://127.0.0.1:8080/stats
echo   Logs    http://127.0.0.1:8080/logs
echo   Pool    http://127.0.0.1:8080/key-pools
echo   Config  http://127.0.0.1:8080/settings
echo.
pause
