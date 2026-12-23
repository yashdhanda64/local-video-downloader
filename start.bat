@echo off
setlocal EnableExtensions

set "YT_ROOT=%~dp0"
set "YT_URL=http://127.0.0.1:5000"
set "YT_HEALTH_URL=http://127.0.0.1:5000/api/status"
set "YT_PORT=5000"
set "YT_VENV_PY=%YT_ROOT%.venv\Scripts\python.exe"
set "YT_APP_PY=%YT_ROOT%app.py"

if not exist "%YT_APP_PY%" (
    echo [ERROR] Could not find app.py in:
    echo   "%YT_ROOT%"
    echo.
    pause
    exit /b 1
)

if not exist "%YT_VENV_PY%" (
    echo [ERROR] Virtual environment Python not found at:
    echo   "%YT_VENV_PY%"
    echo.
    echo Please create the virtual environment and install dependencies first.
    echo See README.md for setup instructions.
    echo.
    pause
    exit /b 1
)

echo Checking if YT Local Downloader is already running...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$url = $env:YT_HEALTH_URL;" ^
    "$port = [int]$env:YT_PORT;" ^
    "try {" ^
    "  $resp = Invoke-RestMethod -Uri $url -TimeoutSec 2 -ErrorAction Stop;" ^
    "  if ($null -ne $resp.yt_dlp_version) { exit 0 }" ^
    "  exit 2;" ^
    "} catch {" ^
    "  $c = New-Object System.Net.Sockets.TcpClient;" ^
    "  try {" ^
    "    $ar = $c.BeginConnect('127.0.0.1', $port, $null, $null);" ^
    "    if ($ar.AsyncWaitHandle.WaitOne(400) -and $c.Connected) { exit 2 }" ^
    "  } catch {} finally { $c.Close() }" ^
    "  exit 1;" ^
    "}"
set "CHECK_CODE=%ERRORLEVEL%"

if "%CHECK_CODE%"=="0" (
    echo Server is already running at %YT_URL%.
    echo Opening your default browser...
    start "" "%YT_URL%"
    exit /b 0
)

if "%CHECK_CODE%"=="2" (
    echo [ERROR] Port %YT_PORT% is already in use by another application.
    echo Close that application or change the PORT environment variable, then try again.
    echo.
    pause
    exit /b 1
)

echo Starting YT Local Downloader...
pushd "%YT_ROOT%" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Could not switch to project folder:
    echo   "%YT_ROOT%"
    echo.
    pause
    exit /b 1
)

start "YT Local Downloader" /MIN "%YT_VENV_PY%" "%YT_APP_PY%"
popd >nul 2>&1

echo Waiting for server to be ready...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$url = $env:YT_HEALTH_URL;" ^
    "$deadline = (Get-Date).AddSeconds(20);" ^
    "while ((Get-Date) -lt $deadline) {" ^
    "  try {" ^
    "    $resp = Invoke-RestMethod -Uri $url -TimeoutSec 1 -ErrorAction Stop;" ^
    "    if ($null -ne $resp.yt_dlp_version) { exit 0 }" ^
    "  } catch {}" ^
    "  Start-Sleep -Milliseconds 250;" ^
    "}" ^
    "exit 1;"

if errorlevel 1 (
    echo [ERROR] The server did not become ready within 20 seconds.
    echo Check the minimized "YT Local Downloader" window for error details.
    echo.
    pause
    exit /b 1
)

echo Server is ready! Opening %YT_URL% in your default browser...
start "" "%YT_URL%"
echo Use stop.bat to shut down the server.
exit /b 0
