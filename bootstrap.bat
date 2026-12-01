@echo off
REM Install the tier-1 training backends (kohya, ai-toolkit, kohaku-moss) into
REM their own isolated venvs under extensions\. Safe to re-run.
setlocal
set "PROJECT_ROOT=%~dp0."

set "PYTHON=%PROJECT_ROOT%\python_embeded\python.exe"
if not exist "%PYTHON%" if exist "%PROJECT_ROOT%\venv\Scripts\python.exe" set "PYTHON=%PROJECT_ROOT%\venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python not found. Install Python 3.10+ or use the portable python_embeded package.
    exit /b 1
  )
  set "PYTHON=python"
)

set "PYTHONUTF8=1"
set "PYTHONPATH=%PROJECT_ROOT%"

"%PYTHON%" "%PROJECT_ROOT%\scripts\cli\bootstrap.py" %*
exit /b %ERRORLEVEL%
