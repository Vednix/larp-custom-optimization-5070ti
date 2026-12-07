@echo off
setlocal
set "HERE=%~dp0"
cd /d "%HERE%"
echo Abrindo janela de acompanhamento e iniciando pre-compilacao completa das 10 fases (1.2.4.1)...
start "" pythonw "%HERE%show_v123_progress.py"
python "%HERE%run_v123_compiler.py" series-x --exe "%HERE%bin\larp.exe" --no-ui %*
set "RC=%ERRORLEVEL%"
echo Finalizado com codigo %RC%.
pause
exit /b %RC%
