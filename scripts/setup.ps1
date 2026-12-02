[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot 'backend'
$MobileDir = Join-Path $ProjectRoot 'mobile'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw 'Python 3.11 이상을 먼저 설치하고 PATH에 추가하세요.'
}

if (-not (Test-Path -LiteralPath $VenvPython)) {
    python -m venv (Join-Path $BackendDir '.venv')
}

& $VenvPython -m pip install -r (Join-Path $BackendDir 'requirements.txt')

$RootEnv = Join-Path $ProjectRoot '.env'
$BackendEnv = Join-Path $BackendDir '.env'
if (-not (Test-Path -LiteralPath $RootEnv)) {
    Copy-Item -LiteralPath (Join-Path $ProjectRoot '.env.example') -Destination $RootEnv
}
if (-not (Test-Path -LiteralPath $BackendEnv)) {
    Copy-Item -LiteralPath (Join-Path $BackendDir '.env.example') -Destination $BackendEnv
}
New-Item -ItemType Directory -Path (Join-Path $BackendDir 'data') -Force | Out-Null

Push-Location $BackendDir
try {
    & $VenvPython -m app.infrastructure.database.seed
} finally {
    Pop-Location
}

if (Get-Command flutter -ErrorAction SilentlyContinue) {
    Push-Location $MobileDir
    try {
        if (-not (Test-Path -LiteralPath (Join-Path $MobileDir 'android\gradlew.bat'))) {
            flutter create --platforms=android --org com.example --project-name toss_stock_screener .
        }
        flutter pub get
    } finally {
        Pop-Location
    }
} else {
    Write-Warning 'Flutter가 PATH에 없어 모바일 의존성 설치를 건너뜁니다.'
}

Write-Host '설정 완료. scripts\run-backend.ps1 로 서버를 실행하세요.'
