$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required.' }
}
& .venv/Scripts/python.exe -m ensurepip --upgrade
& .venv/Scripts/python.exe -m pip install -r backend/requirements.lock
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
npm.cmd ci --prefix frontend
if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
if (-not (Test-Path -LiteralPath '.runtime/postgres/pgsql/bin/initdb.exe')) {
    New-Item -ItemType Directory -Force .runtime | Out-Null
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -Uri 'https://get.enterprisedb.com/postgresql/postgresql-17.7-1-windows-x64-binaries.zip' -OutFile '.runtime/postgres.zip'
    Expand-Archive -LiteralPath '.runtime/postgres.zip' -DestinationPath '.runtime/postgres' -Force
}
& .venv/Scripts/python.exe scripts/local_database.py
if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed.' }
& .venv/Scripts/alembic.exe -c backend/alembic.ini upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed.' }
npm.cmd run build --prefix frontend
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
Write-Host 'Ready. Run .\scripts\start.ps1'
