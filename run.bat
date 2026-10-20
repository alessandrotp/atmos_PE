@echo off
REM Set up the virtual environment (first run only) and run the demo.
REM Usage: run.bat                      all grades, 37.5 t/h
REM        run.bat --grade LLDPE --rate 40
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Creating virtual environment...
    python -m venv .venv || goto :error
    .venv\Scripts\python -m pip install -r requirements.txt || goto :error
)

.venv\Scripts\python demo.py %* || goto :error
exit /b 0

:error
echo Failed.
exit /b 1
