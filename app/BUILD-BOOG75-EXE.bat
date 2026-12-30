@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "PIP_USER=0"
set "PIP_TARGET="
set "PIP_PREFIX="
set "VENV=%~dp0..\release\buildenv"
set "VPY=%VENV%\Scripts\python.exe"
if defined BOOG75_PACKAGE_ONLY goto package
if not exist "%VPY%" (
    py -3.12 -m venv "%VENV%"
    if errorlevel 1 goto failed
)
"%VPY%" -m pip --isolated --disable-pip-version-check install "hidapi>=0.14" "pywebview>=6.0" "pystray>=0.19,<1" "pillow>=10" "pyinstaller>=6.11,<7" "pytest>=8,<10"
if errorlevel 1 goto failed
"%VPY%" -m pip --isolated check
if errorlevel 1 goto failed
"%VPY%" tools/run_boog75_offline_tests.py
if errorlevel 1 goto failed
"%VPY%" -c "import sys; sys.path.insert(0, 'tools'); from validate_keymap import load_keymap, KeymapValidationError; print('Keymap validator import OK')"
if errorlevel 1 goto failed
:package
set "OUT=%~dp0..\release"
"%VPY%" -m PyInstaller --distpath "%OUT%" --workpath "%OUT%\work" --specpath "%OUT%" --noconfirm --clean --onedir --version-file "%~dp0BOOG75-VERSION.txt" --name AetherHE-BOOG75 --icon "%~dp0ui/assets/logo.ico" --add-data "%~dp0ui/index_runtime.html;ui" --add-data "%~dp0ui/layouts;ui/layouts" --add-data "%~dp0ui/assets;ui/assets" --add-data "%~dp0data;data" --collect-all webview --collect-all pythonnet --collect-all clr_loader --paths tools --hidden-import validate_keymap --hidden-import hid --hidden-import pystray._win32 --noconsole boog75_web.py
if errorlevel 1 goto failed
for %%L in (LICENSE NOTICE.md THIRD_PARTY_NOTICES.md BOOG75-MIT-LICENSE.txt AI_DISCLOSURE.md PRIVACY.md) do copy /Y "%%L" "%OUT%\AetherHE-BOOG75\" >nul || goto failed
if not exist "%OUT%\AetherHE-BOOG75\AetherHE-BOOG75.exe" goto failed
start "" /wait "%OUT%\AetherHE-BOOG75\AetherHE-BOOG75.exe" --self-test
if errorlevel 1 goto failed
echo.
echo Build complete: %OUT%\AetherHE-BOOG75\AetherHE-BOOG75.exe
echo Keep the entire %OUT%\AetherHE-BOOG75 directory. Edge WebView2 is still required.
if not defined BOOG75_NONINTERACTIVE pause
exit /b 0
:failed
echo Build failed. Send the complete output above.
if not defined BOOG75_NONINTERACTIVE pause
exit /b 1
