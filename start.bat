@echo off
REM Keep this file ASCII-only: cmd can mis-parse UTF-8 lines and run fragments.
REM Always run from the project root: icons/, wsdl/, ffmpeg.exe are found relative to it.
REM Interpreter order: .venv -> activated conda env -> create .venv (py launcher or python on PATH)
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"

if exist ".venv\Scripts\python.exe" goto run_venv
if defined CONDA_PREFIX (
    set "PY=python"
    goto run
)

REM --- first run: create .venv ---
set "BASEPY="
where py >nul 2>nul && set "BASEPY=py -3"
if not defined BASEPY (
    where python >nul 2>nul && set "BASEPY=python"
)
if not defined BASEPY (
    echo [ERROR] Python not found. Install Python 3.11+ and retry.
    goto fail
)
echo Creating .venv with %BASEPY% ...
%BASEPY% -m venv .venv || goto fail
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail

:run_venv
set "PY=.venv\Scripts\python.exe"

:run
%PY% main.py
if errorlevel 1 goto fail
exit /b 0

:fail
echo.
echo start.bat failed. See messages above.
pause
exit /b 1
