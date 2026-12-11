@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

if not exist data mkdir data

set "PYTHON_CMD=python"
python -c "import sys" >nul 2>nul
if errorlevel 1 (
  py -3 -c "import sys" >nul 2>nul
  if errorlevel 1 (
    echo Python 3 nao foi encontrado. Instale Python 3 ou habilite o Python Launcher.
    pause
    exit /b 1
  )
  set "PYTHON_CMD=py -3"
)

for /f "delims=" %%P in ('%PYTHON_CMD% -c "import sys; print(sys.executable)"') do set "PYTHONW_EXE=%%P"
set "PYTHONW_EXE=!PYTHONW_EXE:python.exe=pythonw.exe!"
if not exist "!PYTHONW_EXE!" (
  echo Nao encontrei pythonw.exe na instalacao selecionada: !PYTHONW_EXE!
  pause
  exit /b 1
)

%PYTHON_CMD% -c "import cryptography" >nul 2>nul
if errorlevel 1 (
  echo Instalando dependencia de criptografia da AURA...
  %PYTHON_CMD% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Nao foi possivel instalar as dependencias.
    pause
    exit /b 1
  )
)

%PYTHON_CMD% -c "import sys; sys.path.insert(0, 'src'); import aura" >nul 2>nul
if errorlevel 1 (
  echo AURA encontrou um erro ao carregar os componentes Python:
  %PYTHON_CMD% -c "import sys; sys.path.insert(0, 'src'); import aura"
  pause
  exit /b 1
)

if exist data\aura.port (
  set /p AURA_PORT=<data\aura.port
  echo(!AURA_PORT!| findstr /r "^[0-9][0-9]*$" >nul
  if not errorlevel 1 (
    curl.exe -fsS --connect-timeout 1 --max-time 2 "http://127.0.0.1:!AURA_PORT!/api/health" 2>nul | findstr /c:"AURA_LOCAL_BUILD_2026_12_11_R3" >nul
    if not errorlevel 1 (
      start "" "http://127.0.0.1:!AURA_PORT!/"
      exit /b 0
    )
  )
  del /q data\aura.port >nul 2>nul
)

start "" "!PYTHONW_EXE!" "%~dp0src\aura.py"
for /l %%I in (1,1,20) do (
  if exist data\aura.port (
    set /p AURA_PORT=<data\aura.port
    echo(!AURA_PORT!| findstr /r "^[0-9][0-9]*$" >nul
    if not errorlevel 1 (
      ping.exe -n 2 127.0.0.1 >nul
      start "" "http://127.0.0.1:!AURA_PORT!/"
      exit /b 0
    )
  )
  ping.exe -n 2 127.0.0.1 >nul
)

echo AURA nao conseguiu abrir um servidor local. Python detectado: %PYTHON_CMD%.
echo Confira a mensagem acima e o arquivo data\aura_startup.log.
if exist data\aura_startup.log type data\aura_startup.log
pause
exit /b 1
