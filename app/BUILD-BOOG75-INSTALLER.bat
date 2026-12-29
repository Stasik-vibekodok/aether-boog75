@echo off
setlocal
cd /d "%~dp0"
rem Build a fresh checked Windows package before creating the installer.
set "ISCC="
rem Optional explicit path: BUILD-BOOG75-INSTALLER.bat "C:\path\ISCC.exe"
if not "%~1"=="" if exist "%~1" set "ISCC=%~1"
rem Check standard Inno Setup 7 (including alternate 64-bit folder names).
for /d %%D in ("%ProgramFiles%\Inno Setup 7*" "%ProgramFiles(x86)%\Inno Setup 7*" "%LOCALAPPDATA%\Programs\Inno Setup 7*") do if not defined ISCC if exist "%%~fD\ISCC.exe" set "ISCC=%%~fD\ISCC.exe"
rem Retain support for Inno Setup 6 and compilers on PATH.
for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    echo Inno Setup 6 or 7 compiler not found in standard locations or PATH.
    echo Install Inno Setup from https://jrsoftware.org/isinfo.php
    echo For a custom install folder, run this BAT with the full path to ISCC.exe as its argument.
    goto failed
)
echo Using Inno Setup compiler: "%ISCC%"
set "BOOG75_NONINTERACTIVE=1"
call BUILD-BOOG75-EXE.bat
if errorlevel 1 goto failed
"%ISCC%" "BOOG75-INSTALLER.iss"
if errorlevel 1 goto failed
if not exist "..\release\AetherHE-BOOG75-2.19.0-R140-Experimental-Setup-RU-EN.exe" goto failed
echo.
echo Installer: ..\release\AetherHE-BOOG75-2.19.0-R140-Experimental-Setup-RU-EN.exe
echo Keep this source archive with any distributed installer. Edge WebView2 is required.
pause
exit /b 0
:failed
echo Installer build failed. Send the full output above.
pause
exit /b 1
