param([string]$ReleaseDirectory = "")
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $ReleaseDirectory) { $ReleaseDirectory = Join-Path $RepoRoot "release" }
$ReleaseRoot = [System.IO.Path]::GetFullPath($ReleaseDirectory)
$VerifyTargets = @(
    [System.IO.Path]::GetFullPath((Join-Path $ReleaseRoot "verify_hybrid")),
    [System.IO.Path]::GetFullPath((Join-Path $ReleaseRoot "verify_standalone"))
)
foreach ($Target in $VerifyTargets) {
    if (-not $Target.StartsWith($ReleaseRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Unsafe verification path: $Target"
    }
    if (Test-Path -LiteralPath $Target) {
        Remove-Item -LiteralPath $Target -Recurse -Force
    }
    New-Item -ItemType Directory -Path $Target | Out-Null
}
$HybridTarget, $StandaloneTarget = $VerifyTargets
Expand-Archive -LiteralPath (Join-Path $ReleaseRoot "futureco_stock_hybrid_research.zip") -DestinationPath $HybridTarget
Expand-Archive -LiteralPath (Join-Path $ReleaseRoot "futureco_stock_standalone_local.zip") -DestinationPath $StandaloneTarget
$Required = @(
    ".env.example", "requirements.txt", "setup.bat", "start.bat", "stop.bat",
    "status.bat", "app", "agents", "workers", "shared", "config", "migrations", "scripts"
)
foreach ($Target in $VerifyTargets) {
    foreach ($Item in $Required) {
        if (-not (Test-Path -LiteralPath (Join-Path $Target $Item))) {
            throw "Missing $Item in $Target"
        }
    }
    $Forbidden = Get-ChildItem -LiteralPath $Target -Recurse -File | Where-Object {
        $_.Name -eq ".env" -or $_.Name -match '\.(db|pem|pfx|key|pid)$'
    }
    if ($Forbidden) { throw "Forbidden file in $Target" }
    $Secret = Get-ChildItem -LiteralPath $Target -Recurse -File | Select-String -Pattern '(AWS_SECRET_ACCESS_KEY|PRIVATE KEY-----|CLOUD_SYNC_TOKEN=[^\s]+|LAB_ADMIN_TOKEN=[^\s]+|TOSSINVEST_CLIENT_SECRET=[^\s]+)' -ErrorAction SilentlyContinue
    if ($Secret) { throw "Possible secret in $Target" }
}
if (-not (Test-Path -LiteralPath (Join-Path $StandaloneTarget "web\index.html"))) {
    throw "Standalone web missing"
}
if (-not (Test-Path -LiteralPath (Join-Path $HybridTarget "README_HYBRID_RESEARCH.md"))) {
    throw "Hybrid README missing"
}
if (-not (Test-Path -LiteralPath (Join-Path $StandaloneTarget "README_STANDALONE_LOCAL.md"))) {
    throw "Standalone README missing"
}
Write-Output "ZIP_STRUCTURE_SECRET_SCAN_PASS"
Get-ChildItem -LiteralPath $ReleaseRoot -Filter "futureco_stock_*.zip" | Select-Object FullName, Length
