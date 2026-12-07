@echo off
setlocal
set "HERE=%~dp0"
set "ROOT=%HERE:~0,-1%"
set "SCRIPT=%HERE%larp_launcher.py"
if not exist "%SCRIPT%" set "SCRIPT=%HERE%tools\launcher\larp_launcher.py"
if not exist "%SCRIPT%" (
    echo [ERROR] larp_launcher.py not found in "%HERE%" or "tools\launcher\".
    pause
    exit /b 1
)
cd /d "%HERE%"
where pythonw >nul 2>&1
if %errorlevel% equ 0 (
    start "" pythonw "%SCRIPT%" "%ROOT%"
    exit /b 0
)
where python >nul 2>&1
if %errorlevel% equ 0 (
    python "%SCRIPT%" "%ROOT%"
    exit /b %ERRORLEVEL%
)
echo [ERROR] Python 3 not found in PATH. Install Python 3.10+ (python.org) and try again.
pause
exit /b 1
