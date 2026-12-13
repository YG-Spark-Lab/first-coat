@echo off
chcp 65001 >nul
setlocal
set "APP_DIR=%~dp0"
set "PY="

rem English edition launcher - same runtime selection as run.bat.

rem Pick a Python that can really import the required packages.
rem A bare "where python" is not enough on Windows 10/11: it also matches the
rem Microsoft Store app-execution alias (WindowsApps\python.exe, a 0 KB stub that
rem only prints "Python was not found"), so the tool would never start and the
rem bundled runtime below would never be reached. Probing the imports rejects
rem both the stub and a Python without dependencies - the same criterion
rem install.bat uses, so the launcher and the installer agree.
python -c "import numpy,trimesh,shapely,manifold3d" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto launch

if exist "%APP_DIR%runtime\python.exe" set "PY=%APP_DIR%runtime\python.exe"
if defined PY goto launch

echo [FirstCoat] No usable Python found.
echo             Run install.bat once, or keep the bundled "runtime" folder
echo             next to this script.
pause
exit /b 1

:launch
"%PY%" "%APP_DIR%firstcoat_en.py"