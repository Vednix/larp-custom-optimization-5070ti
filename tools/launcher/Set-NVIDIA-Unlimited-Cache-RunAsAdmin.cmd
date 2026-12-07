@echo off
setlocal
set "HERE=%~dp0"
set "EXE=%HERE%bin\larp.exe"

net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Solicitando permissao de Administrador para configurar o perfil NVIDIA...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo === Status ANTES ===
"%EXE%" nv-profile
echo.
echo === Aplicando shader heap 2048 MiB + Shader Disk Cache Unlimited (#2512) ===
"%EXE%" nv-profile --mb 2048 --cache-unlimited
echo.
echo === Status DEPOIS ===
"%EXE%" nv-profile
echo.
pause
