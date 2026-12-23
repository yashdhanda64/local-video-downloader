@echo off
setlocal EnableExtensions

set "YT_ROOT=%~dp0"
set "YT_PORT=5000"

echo Checking for YT Local Downloader on port %YT_PORT%...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$port = [int]$env:YT_PORT;" ^
    "$root = [System.IO.Path]::GetFullPath($env:YT_ROOT).TrimEnd('\');" ^
    "$appPath = [System.IO.Path]::GetFullPath((Join-Path $root 'app.py'));" ^
    "$q = [char]34;" ^
    "$appPattern = '(?i)(?:^|[\s' + $q + '''])' + [regex]::Escape($appPath) + '(?:[\s' + $q + ''']|$)';" ^
    "$venvPrefix = [System.IO.Path]::GetFullPath((Join-Path $root '.venv')).TrimEnd('\') + '\';" ^
    "$conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue;" ^
    "if (-not $conns) {" ^
    "  Write-Host ('YT Local Downloader is not running (nothing listening on port ' + $port + ').');" ^
    "  exit 0;" ^
    "}" ^
    "$listenerPids = $conns | Select-Object -ExpandProperty OwningProcess -Unique;" ^
    "$stopped = $false;" ^
    "$foreignFound = $false;" ^
    "foreach ($lpid in $listenerPids) {" ^
    "  if (-not $lpid -or $lpid -le 0) { continue }" ^
    "  $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $lpid) -ErrorAction SilentlyContinue;" ^
    "  if (-not $proc) { continue }" ^
    "  $cmd = [string]$proc.CommandLine;" ^
    "  $exeName = [string]$proc.Name;" ^
    "  $isPython = ($exeName -match '(?i)^python(\d+(\.\d+)*)?\.exe$');" ^
    "  $matchesApp = ($isPython -and ($cmd -match $appPattern));" ^
    "  if (-not $matchesApp) {" ^
    "    $foreignFound = $true;" ^
    "    Write-Host ('[SKIPPED] PID ' + $lpid + ' (' + $exeName + ') is listening on port ' + $port + ' but is not this project''s app.py.');" ^
    "    if ($cmd) { Write-Host ('          Command: ' + $cmd) }" ^
    "    continue;" ^
    "  }" ^
    "  $targetPid = $lpid;" ^
    "  $parentId = $proc.ParentProcessId;" ^
    "  if ($parentId -and $parentId -gt 0) {" ^
    "    $parent = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $parentId) -ErrorAction SilentlyContinue;" ^
    "    if ($parent -and ($parent.Name -match '(?i)^python(\d+(\.\d+)*)?\.exe$') -and ([string]$parent.CommandLine -match $appPattern)) {" ^
    "      if ($parent.ExecutablePath -and $parent.ExecutablePath.StartsWith($venvPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {" ^
    "        $targetPid = $parentId;" ^
    "      }" ^
    "    }" ^
    "  }" ^
    "  Write-Host ('Stopping YT Local Downloader (PID ' + $targetPid + ') and its child processes...');" ^
    "  & taskkill.exe /PID $targetPid /T /F | Out-Null;" ^
    "  if ($LASTEXITCODE -eq 0) {" ^
    "    Write-Host 'Server stopped successfully.';" ^
    "    $stopped = $true;" ^
    "  } else {" ^
    "    Write-Host ('[ERROR] Failed to stop PID ' + $targetPid + ' (taskkill exit code ' + $LASTEXITCODE + ').');" ^
    "    exit 1;" ^
    "  }" ^
    "}" ^
    "if (-not $stopped -and $foreignFound) {" ^
    "  Write-Host 'No matching YT Local Downloader process was stopped.';" ^
    "  exit 1;" ^
    "}" ^
    "if (-not $stopped) {" ^
    "  Write-Host ('YT Local Downloader is not running (nothing listening on port ' + $port + ').');" ^
    "}"

set "STOP_CODE=%ERRORLEVEL%"
echo.
pause
exit /b %STOP_CODE%
