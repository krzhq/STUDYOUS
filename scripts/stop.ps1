$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
if (Test-Path -LiteralPath '.runtime/app.pid') {
    $appProcessId = [int](Get-Content -LiteralPath '.runtime/app.pid')
    $appProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $appProcessId" -ErrorAction SilentlyContinue
    if ($appProcess -and $appProcess.CommandLine -like '*uvicorn app.main:app*' -and $appProcess.ExecutablePath -eq (Join-Path $projectRoot '.venv\Scripts\python.exe')) {
        & taskkill.exe /PID $appProcessId /T /F
    }
    Remove-Item -LiteralPath '.runtime/app.pid'
}
if (Test-Path -LiteralPath '.runtime/postgres/pgsql/bin/pg_ctl.exe') {
    & .runtime/postgres/pgsql/bin/pg_ctl.exe -D .runtime/pgdata stop -m fast
}
