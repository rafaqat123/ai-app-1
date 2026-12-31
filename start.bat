@echo off
rem Starts the backend and the screens, each in its own window.
cd /d "%~dp0"
if not exist .venv (
    echo Run setup.bat first.
    pause
    exit /b 1
)
start "Unani app: backend" cmd /k .venv\Scripts\python -m uvicorn app.main:app
start "Unani app: screens" cmd /k .venv\Scripts\python -m streamlit run ui/streamlit_app.py
