@echo off
setlocal
cd /d "%~dp0"
set "PROFILE=%~1"
if "%PROFILE%"=="" set "PROFILE=STANDALONE_LOCAL"
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\start.ps1" -Profile "%PROFILE%"
endlocal
