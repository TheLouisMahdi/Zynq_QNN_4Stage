@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\program_board.ps1" %*
set "PROGRAM_EXIT=%ERRORLEVEL%"
pause
exit /b %PROGRAM_EXIT%
