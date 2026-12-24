@echo off
chcp 65001 >nul
cd /d "%~dp0"
title LunderCode

set PY=
where python >nul 2>nul && set PY=python
if "%PY%"=="" ( where py >nul 2>nul && set PY=py -3 )
if "%PY%"=="" (
  echo.
  echo Python nao encontrado. Instale o Python 3.10 ou mais novo em https://www.python.org/downloads/
  echo ^(na instalacao, marque "Add python.exe to PATH"^) e abra este arquivo de novo.
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Preparando a LunderCode pela primeira vez, aguarde...
  %PY% -m venv .venv
)
call ".venv\Scripts\activate.bat"
python -m pip install --quiet --disable-pip-version-check -r requirements.txt

rem Abre a LunderCode como aplicativo (pythonw = sem janela preta). Erros vao para %APPDATA%\LunderCode\lundercode.log
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" lundercode_app.py
  exit /b 0
)
python lundercode_app.py
echo.
pause
