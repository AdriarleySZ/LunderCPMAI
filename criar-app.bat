@echo off
rem Cria o aplicativo LunderCode.exe (programa de verdade, com icone, sem janela preta).
chcp 65001 >nul
cd /d "%~dp0"
title Criar o aplicativo LunderCode

set PY=
where python >nul 2>nul && set PY=python
if "%PY%"=="" ( where py >nul 2>nul && set PY=py -3 )
if "%PY%"=="" ( echo Instale o Python 3.10+ em python.org e rode de novo. & pause & exit /b 1 )

if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller
if errorlevel 1 ( echo Falhou ao instalar os pacotes. & pause & exit /b 1 )

python -c "from pathlib import Path; from lundercode import vendor; vendor.garantir(Path('web'))"
if errorlevel 1 ( echo Falhou ao baixar o terminal xterm.js. & pause & exit /b 1 )

python -m PyInstaller --noconfirm --clean --onefile --windowed --name LunderCode ^
  --icon assets\lundercode.ico ^
  --add-data "web;web" --add-data "assets;assets" ^
  --collect-all webview --collect-all winpty ^
  lundercode_app.py
if errorlevel 1 ( echo Falhou ao criar o app. & pause & exit /b 1 )

if not exist "dist\LunderCode.exe" ( echo O PyInstaller nao gerou dist\LunderCode.exe. & pause & exit /b 1 )
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\LunderCode.lnk'); $s.TargetPath='%~dp0dist\LunderCode.exe'; $s.WorkingDirectory='%~dp0dist'; $s.IconLocation='%~dp0assets\lundercode.ico'; $s.Save()"
echo Pronto! O app esta em dist\LunderCode.exe e criei o atalho "LunderCode" na area de trabalho.
pause
