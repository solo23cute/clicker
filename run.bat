@echo off
cd /d "%~dp0"
python -c "import PIL, sounddevice, numpy, pystray" >nul 2>nul
if errorlevel 1 (
  echo Installing the packages Clicker needs...
  python -m pip install -r requirements.txt
)
python -m clicker
if errorlevel 1 pause
