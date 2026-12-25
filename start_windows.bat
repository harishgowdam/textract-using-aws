@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto checkdeps
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if not exist "%PY%" goto missing
:checkdeps
"%PY%" -c "import flask, waitress, boto3, awscrt, PIL" >nul 2>nul
if not errorlevel 1 goto runapp
echo Installing LineLens dependencies into the local .venv folder...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:runapp
"%PY%" app.py --open
if errorlevel 1 goto failed
exit /b 0
:missing
echo Please install Python 3.11 or 3.12 with the Python launcher and try again.
:failed
echo See README.md for manual setup and troubleshooting.
pause
exit /b 1
