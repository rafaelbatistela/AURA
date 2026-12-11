@echo off
cd /d "%~dp0"
py -3 aura.py
if errorlevel 1 (
  echo.
  echo Nao foi possivel iniciar. Instale Python 3 ou confira a conexao com o Ollama.
  pause
)
