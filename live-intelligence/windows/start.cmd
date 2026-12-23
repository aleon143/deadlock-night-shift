@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set code=%errorlevel%
if not defined CI pause
exit /b %code%
