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

rem 1) Prefer 64-bit py launcher if blake3 is already importable
where py >nul 2>&1
if %errorlevel% equ 0 (
    py -3-64 -c "from blake3 import blake3" >nul 2>&1
    if %errorlevel% equ 0 (
        where pyw >nul 2>&1
        if %errorlevel% equ 0 (
            start "" pyw -3-64 "%SCRIPT%" "%ROOT%"
            exit /b 0
        )
        py -3-64 "%SCRIPT%" "%ROOT%"
        exit /b %ERRORLEVEL%
    )
)

rem 2) Otherwise prefer 64-bit python on PATH if blake3 is importable (handles multi-Python installs)
where python >nul 2>&1
if %errorlevel% equ 0 (
    python -c "import struct; from blake3 import blake3; raise SystemExit(0 if struct.calcsize('P')==8 else 1)" >nul 2>&1
    if %errorlevel% equ 0 (
        where pythonw >nul 2>&1
        if %errorlevel% equ 0 (
            start "" pythonw "%SCRIPT%" "%ROOT%"
            exit /b 0
        )
        python "%SCRIPT%" "%ROOT%"
        exit /b %ERRORLEVEL%
    )
)

rem 3) Otherwise prefer any 64-bit Python via py -3-64 (avoids 32-bit MemoryError)
where py >nul 2>&1
if %errorlevel% equ 0 (
    py -3-64 -c "import sys" >nul 2>&1
    if %errorlevel% equ 0 (
        where pyw >nul 2>&1
        if %errorlevel% equ 0 (
            start "" pyw -3-64 "%SCRIPT%" "%ROOT%"
            exit /b 0
        )
        py -3-64 "%SCRIPT%" "%ROOT%"
        exit /b %ERRORLEVEL%
    )
)

rem 4) Fallback to pythonw / python on PATH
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
echo [ERROR] Python 3 not found in PATH. Install Python 3.10+ 64-bit (python.org) and try again.
pause
exit /b 1