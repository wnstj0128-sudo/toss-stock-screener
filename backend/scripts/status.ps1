$ErrorActionPreference = "SilentlyContinue"
$ProjectDir = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ProjectDir "data\futureco.pid"
$ProcessId = if (Test-Path -LiteralPath $PidFile) { Get-Content -LiteralPath $PidFile } else { $null }
$Process = if ($ProcessId) { Get-Process -Id $ProcessId } else { $null }
if (-not $Process) {
    Write-Host "OFFLINE"
    exit 1
}
$Status = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/lab/status" -TimeoutSec 5
Write-Host "RUNNING PID=$ProcessId PROFILE=$($Status.runtime_profile) PAPER=$($Status.paper_mode)"
