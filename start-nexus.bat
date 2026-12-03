@echo off
REM =====================================================================
REM  Nexus - one-click launcher
REM ---------------------------------------------------------------------
REM  Starts the FastAPI backend and the Vite frontend, then opens the UI
REM  in your default browser. Close the two spawned windows to stop Nexus.
REM
REM  Requirements (one-time):
REM    * Python virtualenv at  .venv\  with app\backend\requirements.txt
REM    * Frontend deps installed  (this script installs them on first run)
REM =====================================================================

setlocal EnableExtensions EnableDelayedExpansion
title Nexus - Launcher
cd /d "%~dp0"

set "NEXUS_ROOT=%~dp0"
if "%NEXUS_ROOT:~-1%"=="\" set "NEXUS_ROOT=%NEXUS_ROOT:~0,-1%"

set "BACKEND_HOST=127.0.0.1"
set "BACKEND_PORT=8765"
set "FRONTEND_URL=http://localhost:1420/"
set "HEALTH_URL=http://%BACKEND_HOST%:%BACKEND_PORT%/api/health"

echo ============================================================
echo    N E X U S   -   Personal AI Agent
echo ============================================================
echo    Root: %NEXUS_ROOT%
echo.

REM --- Redirect heavy caches to the D: drive (mirrors scripts\env.ps1) ---
set "CACHE=%NEXUS_ROOT%\.cache"
set "PIP_CACHE_DIR=%CACHE%\pip"
set "PYTHONPYCACHEPREFIX=%CACHE%\pyc"
set "npm_config_cache=%CACHE%\npm"
set "CARGO_TARGET_DIR=%CACHE%\cargo-target"
set "HF_HOME=%CACHE%\hf"
set "TORCH_HOME=%CACHE%\torch"
set "OLLAMA_MODELS=%NEXUS_ROOT%\models\ollama"
for %%D in (pip pyc npm cargo-target hf torch) do (
  if not exist "%CACHE%\%%D" mkdir "%CACHE%\%%D" >nul 2>&1
)
if not exist "%OLLAMA_MODELS%" mkdir "%OLLAMA_MODELS%" >nul 2>&1

REM --- Preflight checks ---------------------------------------------------
if not exist "%NEXUS_ROOT%\.venv\Scripts\python.exe" (
  echo [ERROR] Python virtual environment not found at: .venv\
  echo         Create it once with:
  echo             python -m venv .venv
  echo             .venv\Scripts\pip install -r app\backend\requirements.txt
  echo.
  pause
  exit /b 1
)

if not exist "%NEXUS_ROOT%\.env" (
  echo [WARN] No .env file found - creating one from .env.example.
  echo        Add your API keys to .env before using cloud providers.
  copy /y "%NEXUS_ROOT%\.env.example" "%NEXUS_ROOT%\.env" >nul
  echo.
)

if not exist "%NEXUS_ROOT%\app\frontend\node_modules" (
  echo [SETUP] First run: installing frontend dependencies...
  pushd "%NEXUS_ROOT%\app\frontend"
  call npm install
  if errorlevel 1 (
    echo [ERROR] npm install failed. Install Node.js 18+ and retry.
    popd
    pause
    exit /b 1
  )
  popd
  echo.
)

REM --- 1) Backend ---------------------------------------------------------
echo [1/3] Starting backend  -^> http://%BACKEND_HOST%:%BACKEND_PORT%
start "Nexus Backend" /D "%NEXUS_ROOT%" cmd /k ""%NEXUS_ROOT%\.venv\Scripts\python.exe" -m uvicorn nexus_backend.main:app --app-dir "%NEXUS_ROOT%\app\backend" --host %BACKEND_HOST% --port %BACKEND_PORT%"

REM --- 2) Frontend --------------------------------------------------------
echo [2/3] Starting frontend -^> %FRONTEND_URL%
start "Nexus Frontend" /D "%NEXUS_ROOT%\app\frontend" cmd /k "npm run dev"

REM --- 3) Wait for the backend to be healthy, then open the browser ------
echo [3/3] Waiting for Nexus to come online (this can take ~30s)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "for ($i=0; $i -lt 90; $i++) { try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 '%HEALTH_URL%').StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 1000 }; exit 1"
if "%ERRORLEVEL%"=="0" (
  echo     Backend is healthy. Opening the interface...
  start "" "%FRONTEND_URL%"
) else (
  echo     Timed out waiting for the backend. Open %FRONTEND_URL% manually in a moment.
)

echo.
echo ============================================================
echo   Nexus is running.
echo     Backend  window : "Nexus Backend"   (%HEALTH_URL%)
echo     Frontend window : "Nexus Frontend"  (%FRONTEND_URL%)
echo   Close BOTH windows to stop Nexus.
echo ============================================================
echo.
pause
endlocal
