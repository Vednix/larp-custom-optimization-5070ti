@echo off
setlocal
set "HERE=%~dp0"
set "ROOT=%HERE:~0,-1%"
set "GUI=%HERE%tools\save-manager\manage_saves_gui.py"
if not exist "%GUI%" set "GUI=%HERE%manage_saves_gui.py"
set "PS1=%HERE%tools\save-manager\manage_saves.ps1"
if not exist "%PS1%" set "PS1=%HERE%manage_saves.ps1"

if /i "%~1"=="--cli" goto run_cli_menu
if /i "%~1"=="-cli" goto run_cli_menu
if not "%~1"=="" goto run_cli_args
if not exist "%GUI%" goto run_cli_menu

where pyw >nul 2>nul
if errorlevel 1 goto try_pythonw
start "" pyw -3 "%GUI%" "%ROOT%"
exit /b 0

:try_pythonw
where pythonw >nul 2>nul
if errorlevel 1 goto try_py
start "" pythonw "%GUI%" "%ROOT%"
exit /b 0

:try_py
where py >nul 2>nul
if errorlevel 1 goto try_python
start "" py -3 "%GUI%" "%ROOT%"
exit /b 0

:try_python
where python >nul 2>nul
if errorlevel 1 goto run_cli_menu
start "" python "%GUI%" "%ROOT%"
exit /b 0

:run_cli_menu
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -LarpRoot "%ROOT%"
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%

:run_cli_args
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -LarpRoot "%ROOT%" %*
exit /b %ERRORLEVEL%
