@echo off
setlocal
cd /d "%~dp0"
echo ===============================================
echo     NetPilot Campus - Installation Windows
echo ===============================================
where py >nul 2>&1
if %errorlevel% equ 0 (
  py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
  if errorlevel 1 goto NO_PYTHON
  py -3 -m venv .venv
) else (
  where python >nul 2>&1
  if errorlevel 1 goto NO_PYTHON
  python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
  if errorlevel 1 goto NO_PYTHON
  python -m venv .venv
)
if errorlevel 1 goto FAILURE
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto FAILURE
echo.
echo Installation terminee. Lancement de NetPilot Campus.
call Lancer.bat
exit /b 0
:NO_PYTHON
echo Python 3.10 ou version superieure est necessaire.
echo Installez Python depuis https://www.python.org/downloads/windows/ puis relancez.
pause
exit /b 1
:FAILURE
echo Installation impossible. Verifiez Python, vos droits et votre acces Internet/pip.
pause
exit /b 1
