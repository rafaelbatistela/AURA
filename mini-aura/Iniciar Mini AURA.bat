@echo off
cd /d "%~dp0"
if not exist "payload\python\python.exe" (
  echo Mini AURA ainda nao foi preparada neste pendrive.
  echo Execute Preparar Mini AURA.bat uma vez com internet.
  pause
  exit /b 1
)
if not exist "payload\engine\llama-server.exe" (
  echo O motor local da Mini AURA nao foi encontrado.
  echo Execute Preparar Mini AURA.bat uma vez com internet.
  pause
  exit /b 1
)
if not exist "payload\qwen2.5-1.5b.gguf" (
  echo O modelo local da Mini AURA nao foi encontrado.
  echo Execute Preparar Mini AURA.bat uma vez com internet.
  pause
  exit /b 1
)
"payload\python\python.exe" mini_aura.py
if errorlevel 1 (
  echo.
  echo A Mini AURA encontrou um erro. Consulte mini-aura\README.md.
  pause
)
