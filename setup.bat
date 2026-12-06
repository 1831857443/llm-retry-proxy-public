@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title llm-retry-proxy 

echo ============================================
echo   llm-retry-proxy  һ
echo ============================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [] δ⵽ pythonȰװ Python 3.10+  PATH
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] ⻷ .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [] ⻷ʧ
        pause
        exit /b 1
    )
) else (
    echo [1/3] ⻷Ѵ
)

echo [2/3] װ...
call ".venv\Scripts\activate.bat"
python -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo [] װʧܣ requirements.txt
    pause
    exit /b 1
)

if not exist ".env" (
    echo [3/3] ״У .env
    echo.
    call :configure_env
    echo.
    echo [OK]  .env ^( RETRY_STATUS_CODES^) ֱӱ༭ļ
    echo.
    pause
) else (
    echo [3/3] ʹ .env
)
echo.

echo ============================================
echo   ת ^(Ctrl+C ֹͣ^)
echo ============================================
python main.py
pause
exit /b 0

:configure_env
set "UPSTREAM_URL="
set /p UPSTREAM_URL="εַ [https://provider-d.example.com/v2]: "
if not defined UPSTREAM_URL set "UPSTREAM_URL=https://provider-d.example.com/v2"

set "PROVIDER="
set /p PROVIDER="Ӧ̱ǩ provider_d [provider_d]: "
if not defined PROVIDER set "PROVIDER=provider_d"

set "LISTEN_PORT="
set /p LISTEN_PORT="˿ [8080]: "
if not defined LISTEN_PORT set "LISTEN_PORT=8080"

set "RETRY_INTERVAL="
set /p RETRY_INTERVAL="Լ [1.0]: "
if not defined RETRY_INTERVAL set "RETRY_INTERVAL=1.0"

set "MAX_RETRIES="
set /p MAX_RETRIES="Դ (0=ֱɹ) [60]: "
if not defined MAX_RETRIES set "MAX_RETRIES=60"

(
echo UPSTREAM_URL=%UPSTREAM_URL%
echo.
echo LISTEN_HOST=0.0.0.0
echo LISTEN_PORT=%LISTEN_PORT%
echo.
echo RETRY_INTERVAL=%RETRY_INTERVAL%
echo RETRY_BACKOFF=false
echo RETRY_BACKOFF_MAX=60
echo RETRY_INTERVAL_429=5.0
echo RETRY_BACKOFF_429=true
echo RETRY_BACKOFF_MAX_429=60
echo MAX_RETRIES=%MAX_RETRIES%
echo RETRY_STATUS_CODES=503,502,504,529,429
echo.
echo TIMEOUT=300
echo CONNECT_TIMEOUT=10
echo.
echo PROVIDER=%PROVIDER%
echo LOG_DIR=logs
echo LOG_RETENTION_DAYS=30
echo.
echo LOG_LEVEL=INFO
) > ".env"
exit /b 0
