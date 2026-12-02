[CmdletBinding()]
param([string]$ApiBaseUrl = '')

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$MobileDir = Join-Path $ProjectRoot 'mobile'
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) {
    throw 'Flutter SDK를 설치하고 flutter 명령을 PATH에 추가하세요.'
}
flutter devices
Push-Location $MobileDir
try {
    if ($ApiBaseUrl) {
        flutter run --dart-define="API_BASE_URL=$ApiBaseUrl"
    } else {
        flutter run
    }
} finally {
    Pop-Location
}
