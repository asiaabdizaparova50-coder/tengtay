$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$logFile = Join-Path $PSScriptRoot "tengtay-server.log"

if (-not (Test-Path $python)) {
    throw "Project virtual environment not found: $python"
}

$listener = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue
if ($listener) {
    exit 0
}

& $python -m apps.accounts.compile_catalogs *>> $logFile
if ($LASTEXITCODE -ne 0) {
    throw "Could not compile the project's translation catalogs."
}

& $python manage.py runserver 0.0.0.0:8000 *>> $logFile
if ($LASTEXITCODE -ne 0) {
    throw "Django development server exited with code $LASTEXITCODE."
}
