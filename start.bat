@echo off
REM Keep this file ASCII-only: cmd can mis-parse UTF-8 lines and run fragments.
REM Always run from the project root: icons/, wsdl/, ffmpeg.exe are found relative to it.
REM Interpreter order: .venv -> activated conda env -> create .venv (py launcher or python on PATH)
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"

if exist ".venv\Scripts\python.exe" goto venv_ready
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

:venv_ready
set "PY=.venv\Scripts\python.exe"
REM .venv\requirements.installed is a copy of requirements.txt written only after pip
REM succeeds. If it is missing (last install failed or was interrupted) or differs
REM (requirements.txt was edited), install again instead of starting a broken .venv.
fc /b requirements.txt .venv\requirements.installed >nul 2>nul && goto run
echo Installing packages from requirements.txt ...
%PY% -m pip install -r requirements.txt || goto fail
copy /y requirements.txt .venv\requirements.installed >nul || goto fail

:run
REM Fetch ffmpeg.exe / ffprobe.exe / go2rtc.exe if missing or not the pinned version.
REM Failures only warn (e.g. offline PC): main.py still starts with whatever exists.
%PY% download_deps.py
%PY% main.py
if errorlevel 1 goto fail
exit /b 0

:fail
echo.
echo start.bat failed. See messages above.
pause
exit /b 1
