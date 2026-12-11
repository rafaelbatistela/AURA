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
start "" /D "%~dp0" pythonw.exe aura.py
timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:8765"
