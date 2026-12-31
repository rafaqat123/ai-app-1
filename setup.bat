@echo off
rem First-time setup on Windows. Safe to run again after an update.
cd /d "%~dp0"
if not exist .venv (
    py -3 -m venv .venv || goto failed
)
.venv\Scripts\python -m pip install -q -r requirements.txt || goto failed
.venv\Scripts\python setup_local.py || goto failed
pause
exit /b 0

:failed
echo.
echo Setup did not finish. Read the message above.
echo If "py" was not found, install Python 3.11 or newer from https://www.python.org/downloads
pause
exit /b 1
