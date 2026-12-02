$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot 'backend'
$Python = Join-Path $BackendDir '.venv\Scripts\python.exe'
Push-Location $BackendDir
try {
    & $Python -m ruff check --ignore B008,E501 app tests
    & $Python -m mypy app
    & $Python -m pytest -q
} finally {
    Pop-Location
}
