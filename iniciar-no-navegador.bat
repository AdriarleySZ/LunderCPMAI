@echo off
rem Plano B: abre a LunderCode no navegador, caso a janela propria de algum problema.
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" ( call "%~dp0iniciar.bat" & exit /b )
call ".venv\Scripts\activate.bat"
python lundercode_app.py --navegador
pause
