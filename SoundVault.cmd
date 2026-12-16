@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || goto fail
)
set "PY=.venv\Scripts\python.exe"
fc /b requirements.txt .venv\installed.txt >nul 2>&1
if errorlevel 1 (
    "%PY%" -m pip install --only-binary=:all: -r requirements.txt || goto fail
    copy /Y requirements.txt .venv\installed.txt >nul || goto fail
)
if /i "%~1"=="build" goto build
if /i "%~1"=="portable" goto build
"%PY%" soundvault.py || goto fail
exit /b 0

:build
"%PY%" -m pip install pyinstaller==6.16.0 || goto fail
"%PY%" -m unittest -v || goto fail
if /i "%~1"=="portable" (
    "%PY%" build_windows.py onefile || goto fail
    echo Built dist\SoundVault.exe
) else (
    "%PY%" build_windows.py onedir || goto fail
    echo Built dist\SoundVault\SoundVault.exe
)
exit /b 0

:fail
echo SoundVault requires 64-bit Python 3.12 with the Python launcher.
pause
exit /b 1
