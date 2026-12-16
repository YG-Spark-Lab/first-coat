@echo off
chcp 65001 >nul
setlocal
echo Installing dependencies into bundled runtime...
"%~dp0runtime\python.exe" -m pip install -r "%~dp0requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn --no-warn-script-location
if %errorlevel% neq 0 (
    echo Retrying with official index...
    "%~dp0runtime\python.exe" -m pip install -r "%~dp0requirements.txt" --no-warn-script-location
)
echo.
echo Done!
pause
