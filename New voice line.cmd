@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "VIRTUAL_ENV="
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "HF_HUB_OFFLINE=1"
set "CU_STUDIO_CHECK="
if /i "%~1"=="--check" goto check
start "" "%~dp0Voice Studio.exe"
exit /b %errorlevel%
:check
"%~dp0.venv\Scripts\python.exe" -s -B -X utf8 "%~dp0App\tools\studio.pyw" %*
exit /b %errorlevel%
