@echo off
setlocal
set "HERE=%~dp0"
cd /d "%HERE%"
where pythonw >nul 2>&1
if %errorlevel% equ 0 (
    start "" pythonw "%HERE%tools\launcher\larp_launcher.py" "%HERE:~0,-1%"
    exit /b 0
)
where python >nul 2>&1
if %errorlevel% equ 0 (
    python "%HERE%tools\launcher\larp_launcher.py" "%HERE:~0,-1%"
    exit /b %ERRORLEVEL%
)
echo [ERROR] Python 3 not found in PATH. Install Python 3.10+ (python.org) and try again.
pause
exit /b 1
