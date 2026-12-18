@echo off
rem Run from source. The first run installs the required packages, so it takes a while.
rem (ASCII-only on purpose: cmd.exe misreads UTF-8 batch files on Korean Windows.)
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || goto :error
)
set "PYTHONPATH=%~dp0src"
start "" ".venv\Scripts\pythonw.exe" -m doumi %*
exit /b 0

:error
echo Setup failed. Please check that Python 3.10 or newer is installed.
pause
exit /b 1
