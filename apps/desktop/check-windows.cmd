@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONPATH="
set "PYTHONHOME="
set "QT_QPA_PLATFORM=windows"
set "PYTHONUTF8=1"
echo Cykord Media staging - interactive Windows check
echo This creates a local virtual environment and installs desktop requirements.
py -3.13 -c "import sys; sys.exit(sys.platform != 'win32' or sys.version_info[:2] != (3, 13))"
if errorlevel 1 goto python
if not exist ".venv-check\Scripts\python.exe" (
    py -3.13 -m venv .venv-check
    if errorlevel 1 goto failed
)
set "PY=.venv-check\Scripts\python.exe"
"%PY%" -m pip install --only-binary=:all: -r requirements.txt || goto failed
"%PY%" -m pip check || goto failed
echo Sign in as studio-demo in the browser within two minutes.
echo Leave all three desktop windows to open and close automatically.
"%PY%" staging.py --check
if errorlevel 1 goto failed
echo PASS - Windows staging desktop check. Sign out of Keycloak in your browser.
pause
exit /b 0
:python
echo Install Python 3.13 with the Windows py launcher, then retry.
:failed
echo STOPPED - no pass recorded. Share only the error type, never passwords or tokens.
pause
exit /b 1
