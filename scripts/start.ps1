param([switch]$Build)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) { throw 'Run scripts/setup.ps1 first.' }
& .venv/Scripts/python.exe scripts/local_database.py
if ($LASTEXITCODE -ne 0) { throw 'Database startup failed.' }
& .venv/Scripts/alembic.exe -c backend/alembic.ini upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed.' }
if ($Build -or -not (Test-Path -LiteralPath 'frontend/dist/index.html')) {
    npm.cmd run build --prefix frontend
    if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
}
try {
    $appHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 2
    if ($appHealth.status -eq 'ok') { Write-Host 'Studyous is already running: http://localhost:8000'; exit 0 }
} catch { }
$env:PYTHONPATH = Join-Path $projectRoot 'backend'
$process = Start-Process -FilePath (Join-Path $projectRoot '.venv/Scripts/python.exe') -ArgumentList @('-m','uvicorn','app.main:app','--host','0.0.0.0','--port','8000','--workers','1','--no-access-log') -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput '.runtime/app.log' -RedirectStandardError '.runtime/app-error.log' -PassThru
$process.Id | Set-Content -LiteralPath '.runtime/app.pid'
for ($attempt = 0; $attempt -lt 90; $attempt++) {
    try {
        $appHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 1
        if ($appHealth.status -eq 'ok') { Write-Host 'Studyous: http://localhost:8000'; exit 0 }
    } catch { Start-Sleep -Milliseconds 500 }
}
throw 'Startup failed. See .runtime/app-error.log'
