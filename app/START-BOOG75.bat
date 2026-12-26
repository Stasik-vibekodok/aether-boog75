@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PIP_USER=0"
set "PIP_TARGET="
set "PIP_PREFIX="
set "VENV=%~dp0.venv-boog75"
set "VPY=%VENV%\Scripts\python.exe"
if not exist "%~dp0boog75_web.py" (
    echo Place this BAT in the extracted BOOG75 app folder beside boog75_web.py.
    goto failed
)
if not exist "%VPY%" (
    echo Creating isolated Python 3.12 environment...
    py -3.12 -m venv "%VENV%"
    if errorlevel 1 goto failed
)
"%VPY%" -m pip --version >nul 2>&1
if errorlevel 1 (
    "%VPY%" -m ensurepip --upgrade
    if errorlevel 1 goto failed
)
"%VPY%" -c "import hid, webview, pystray, PIL" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies into the local environment only...
    "%VPY%" -m pip --isolated --disable-pip-version-check install "hidapi>=0.14" "pywebview>=6.0" "pystray>=0.19,<1" "pillow>=10"
    if errorlevel 1 goto failed
)
"%VPY%" -m pip --isolated check
if errorlevel 1 goto failed
"%VPY%" "%~dp0boog75_web.py" --self-test
if errorlevel 1 goto failed
rem No console window: closing Aether leaves it in the tray.
start "" "%VENV%\Scripts\pythonw.exe" "%~dp0boog75_web.py"
exit /b 0
:failed
echo.
echo Launch failed. Send the full output above.
echo To retry with a fresh environment, close the app and rename .venv-boog75, then run this BAT again.
pause
exit /b 1
