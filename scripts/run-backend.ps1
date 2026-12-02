[CmdletBinding()]
param([switch]$ListenAll)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot 'backend'
$Python = Join-Path $BackendDir '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) {
    throw '가상환경이 없습니다. 먼저 scripts\setup.ps1을 실행하세요.'
}
$HostAddress = if ($ListenAll) { '0.0.0.0' } else { '127.0.0.1' }
Push-Location $BackendDir
try {
    & $Python -m uvicorn app.main:app --host $HostAddress --port 8000 --reload
} finally {
    Pop-Location
}
