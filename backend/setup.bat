@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv 2>nul || python -m venv .venv
)
call ".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
call ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
if not exist ".env" copy ".env.example" ".env" >nul
if not exist "data" mkdir "data"
call ".venv\Scripts\python.exe" -m app.infrastructure.database.seed
if errorlevel 1 exit /b 1
echo.
echo Setup complete. Edit .env, then run start.bat.
endlocal
