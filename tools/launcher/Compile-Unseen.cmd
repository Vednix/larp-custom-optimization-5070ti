@echo off
setlocal
set "HERE=%~dp0"
cd /d "%HERE%"
echo Abrindo janela de acompanhamento e iniciando pre-compilacao das Fases 8-10 (PS09 + SGD5 ineditos)...
start "" pythonw "%HERE%show_v123_progress.py"
python "%HERE%run_v123_compiler.py" --unseen-only series-x --exe "%HERE%bin\larp.exe" --no-ui %*
set "RC=%ERRORLEVEL%"
echo Finalizado com codigo %RC%.
pause
exit /b %RC%
