@echo off
setlocal
set "HERE=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%HERE%tools\save-manager\manage_saves.ps1" -LarpRoot "%HERE:~0,-1%" %*
set "RC=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RC%
