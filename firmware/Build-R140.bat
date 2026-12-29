@echo off
py -3 "%~dp0build140.py" %*
set "result=%errorlevel%"
pause
exit /b %result%
