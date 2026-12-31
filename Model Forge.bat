@echo off
rem A fallback for Model Forge.exe: starts the app in its own window, setting it up first when needed.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    python run.py --setup || (pause & exit /b 1)
)
start "" ".venv\Scripts\pythonw.exe" run.py --app
