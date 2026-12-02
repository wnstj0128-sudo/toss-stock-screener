$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ProjectDir "data\futureco.pid"
if (-not (Test-Path -LiteralPath $PidFile)) {
    Write-Host "FutureCo is not running."
    exit 0
}
$ProcessId = Get-Content -LiteralPath $PidFile
$Process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
if ($Process) { Stop-Process -Id $ProcessId -ErrorAction Stop }
Remove-Item -LiteralPath $PidFile -Force
Write-Host "FutureCo stopped."
