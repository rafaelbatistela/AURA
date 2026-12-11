@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0preparar.ps1"
if errorlevel 1 (
  echo.
  echo Nao foi possivel preparar a Mini AURA. Confira a conexao e o espaco livre.
  pause
)
