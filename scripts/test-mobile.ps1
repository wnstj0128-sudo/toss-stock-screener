$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$MobileDir = Join-Path $ProjectRoot 'mobile'
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) {
    throw 'Flutter SDK를 설치하고 flutter 명령을 PATH에 추가하세요.'
}
Push-Location $MobileDir
try {
    flutter pub get
    flutter analyze
    flutter test
} finally {
    Pop-Location
}
