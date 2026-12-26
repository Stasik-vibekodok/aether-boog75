@echo off
py -3 "%~dp0build.py" %*
set "result=%errorlevel%"
pause
exit /b %result%
