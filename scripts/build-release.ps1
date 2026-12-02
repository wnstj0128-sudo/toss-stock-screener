param([string]$OutputDirectory = "")
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendRoot = Join-Path $RepoRoot "backend"
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $RepoRoot "release" }
$OutputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
$StagingRoot = [System.IO.Path]::GetFullPath((Join-Path $OutputDirectory ".staging"))
if (-not $StagingRoot.StartsWith($OutputDirectory, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Unsafe staging path"
}
if (Test-Path -LiteralPath $StagingRoot) { Remove-Item -LiteralPath $StagingRoot -Recurse -Force }
New-Item -ItemType Directory -Path $StagingRoot -Force | Out-Null

function Copy-CleanDirectory {
    param([string]$Source, [string]$Destination)
    $SourcePath = [System.IO.Path]::GetFullPath($Source)
    Get-ChildItem -LiteralPath $SourcePath -Recurse -File | Where-Object {
        $_.FullName -notmatch '[\\/](\.venv|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|data)[\\/]' -and
        $_.Name -notmatch '\.(pyc|pyo|db|db-shm|db-wal|log|pid|zip)$' -and
        $_.Name -ne '.env'
    } | ForEach-Object {
        $Relative = $_.FullName.Substring($SourcePath.Length).TrimStart('\', '/')
        $Target = Join-Path $Destination $Relative
        $TargetParent = Split-Path -Parent $Target
        if (-not (Test-Path -LiteralPath $TargetParent)) {
            New-Item -ItemType Directory -Path $TargetParent -Force | Out-Null
        }
        Copy-Item -LiteralPath $_.FullName -Destination $Target
    }
}

function Build-Package {
    param([string]$Name, [string]$Profile)
    $PackageRoot = Join-Path $StagingRoot $Name
    New-Item -ItemType Directory -Path $PackageRoot -Force | Out-Null
    $Directories = @("app", "api", "web", "agents", "workers", "shared", "config", "migrations", "scripts", "deployments")
    foreach ($Directory in $Directories) {
        Copy-CleanDirectory -Source (Join-Path $BackendRoot $Directory) -Destination (Join-Path $PackageRoot $Directory)
    }
    foreach ($File in @("requirements.txt", "pyproject.toml", "setup.bat", "stop.bat", "status.bat", "setup.sh", "start.sh", "stop.sh", "status.sh")) {
        Copy-Item -LiteralPath (Join-Path $BackendRoot $File) -Destination (Join-Path $PackageRoot $File)
    }
    if ($Profile -eq "HYBRID_RESEARCH") {
        Copy-Item -LiteralPath (Join-Path $BackendRoot "deployments\hybrid_research\.env.example") -Destination (Join-Path $PackageRoot ".env.example")
        Copy-Item -LiteralPath (Join-Path $BackendRoot "deployments\hybrid_research\start.bat") -Destination (Join-Path $PackageRoot "start.bat")
        Copy-Item -LiteralPath (Join-Path $BackendRoot "README_HYBRID_RESEARCH.md") -Destination (Join-Path $PackageRoot "README_HYBRID_RESEARCH.md")
    } else {
        Copy-Item -LiteralPath (Join-Path $BackendRoot "deployments\standalone_local\.env.example") -Destination (Join-Path $PackageRoot ".env.example")
        Copy-Item -LiteralPath (Join-Path $BackendRoot "deployments\standalone_local\start.bat") -Destination (Join-Path $PackageRoot "start.bat")
        Copy-Item -LiteralPath (Join-Path $BackendRoot "README_STANDALONE_LOCAL.md") -Destination (Join-Path $PackageRoot "README_STANDALONE_LOCAL.md")
    }
    $Forbidden = Get-ChildItem -LiteralPath $PackageRoot -Recurse -File | Where-Object {
        $_.Name -eq '.env' -or $_.Name -match '\.(pem|pfx|key|db|db-wal|db-shm)$'
    }
    if ($Forbidden) { throw "Forbidden secret/data files found in package: $($Forbidden.FullName -join ', ')" }
    $SecretText = Get-ChildItem -LiteralPath $PackageRoot -Recurse -File | Select-String -Pattern '(AWS_SECRET_ACCESS_KEY|PRIVATE KEY-----|CLOUD_SYNC_TOKEN=[^\s]+|LAB_ADMIN_TOKEN=[^\s]+|TOSSINVEST_CLIENT_SECRET=[^\s]+)' -ErrorAction SilentlyContinue
    if ($SecretText) { throw "Possible secret value found in package" }
    $ZipPath = Join-Path $OutputDirectory "$Name.zip"
    if (Test-Path -LiteralPath $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }
    # bsdtar writes portable forward-slash ZIP entries. Compress-Archive writes
    # backslash entry names on Windows, which Linux's zipfile treats as literals.
    & tar.exe -a -c -f $ZipPath -C $PackageRoot .
    if ($LASTEXITCODE -ne 0) { throw "Failed to create portable ZIP: $ZipPath" }
    return Get-Item -LiteralPath $ZipPath
}

$Hybrid = Build-Package -Name "futureco_stock_hybrid_research" -Profile "HYBRID_RESEARCH"
$Standalone = Build-Package -Name "futureco_stock_standalone_local" -Profile "STANDALONE_LOCAL"
Write-Output "$($Hybrid.FullName)|$($Hybrid.Length)"
Write-Output "$($Standalone.FullName)|$($Standalone.Length)"
