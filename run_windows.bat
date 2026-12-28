@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  py -3 -m venv .venv || (echo Python 3.10+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
)
call ".venv\Scripts\activate.bat"
if not exist ".venv\.installed" (
  python -m pip install --upgrade pip
  pip install -r requirements.txt && echo ok> ".venv\.installed"
)
if not exist ".env" copy ".env.example" ".env" >nul
start "" http://127.0.0.1:5000
python serve.py
pause
