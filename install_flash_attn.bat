@echo off
REM Thin forwarder. flash-attn is per-engine now: training runs in an isolated
REM venv under extensions\<engine>\, so installing into the GUI environment has
REM no effect on training. Use `scripts\cli\bootstrap.py` for a full install, or
REM this script to target one engine.
setlocal
set "PROJECT_ROOT=%~dp0."
set "ENGINE=%~1"
if "%ENGINE%"=="" set "ENGINE=kohya"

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

echo flash-attn is optional and only affects the engine you name.
echo Target engine: %ENGINE%
echo.
"%PYTHON%" "%PROJECT_ROOT%\scripts\cli\install_flash_attn.py" --engine "%ENGINE%" %2 %3 %4 %5
exit /b %ERRORLEVEL%
