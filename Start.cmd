@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import ifcopenshell, shapely, numpy; assert int(shapely.__version__.split('.')[0]) == 2" 2>nul || ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" checker.py
if not errorlevel 1 exit /b
:failed
echo Install Python 3.12 x64 with Python Launcher and Tk, then retry.
pause
