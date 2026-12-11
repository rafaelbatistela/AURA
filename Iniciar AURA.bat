@echo off
cd /d "%~dp0"
python -c "import cryptography" >nul 2>&1
if errorlevel 1 python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Nao foi possivel instalar os componentes de seguranca.
  pause
  exit /b 1
)
python aura.py
if errorlevel 1 (
  echo.
  echo Nao foi possivel iniciar. Instale Python 3 ou confira a conexao com o Ollama.
  pause
)
