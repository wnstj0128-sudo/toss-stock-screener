param([string]$Profile = "STANDALONE_LOCAL")
$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectDir
if (-not (Test-Path -LiteralPath ".venv\Scripts\python.exe")) {
    throw "Run setup.bat first."
}
if (-not (Test-Path -LiteralPath ".env")) {
    Copy-Item -LiteralPath ".env.example" -Destination ".env"
}
if (-not (Test-Path -LiteralPath "data")) { New-Item -ItemType Directory -Path "data" | Out-Null }
$PidFile = Join-Path $ProjectDir "data\futureco.pid"
if (Test-Path -LiteralPath $PidFile) {
    $ExistingPid = Get-Content -LiteralPath $PidFile -ErrorAction SilentlyContinue
    if ($ExistingPid -and (Get-Process -Id $ExistingPid -ErrorAction SilentlyContinue)) {
        Write-Host "FutureCo is already running (PID $ExistingPid)."
        exit 0
    }
}
$env:RUNTIME_PROFILE = $Profile
$env:AUTO_START_WORKERS = "true"
$Process = Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory $ProjectDir -WindowStyle Hidden -PassThru
Set-Content -LiteralPath $PidFile -Value $Process.Id
Start-Sleep -Seconds 2
Write-Host "FutureCo started: $Profile (PID $($Process.Id))"
Write-Host "Web: http://127.0.0.1:8000/lab/"
