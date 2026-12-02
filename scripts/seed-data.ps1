$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot 'backend'
$Python = Join-Path $BackendDir '.venv\Scripts\python.exe'
Push-Location $BackendDir
try {
    & $Python -m app.infrastructure.database.seed
} finally {
    Pop-Location
}
