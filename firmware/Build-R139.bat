@echo off
py -3 "%~dp0build139.py" %*
set "result=%errorlevel%"
pause
exit /b %result%
