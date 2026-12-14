@echo off
chcp 65001 >nul
setlocal
echo Installing dependencies into bundled runtime...
"%~dp0runtime\python.exe" -m pip install -r "%~dp0requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn --no-warn-script-location
if %errorlevel% neq 0 (
    echo Retrying with official index...
    "%~dp0runtime\python.exe" -m pip install -r "%~dp0requirements.txt" --no-warn-script-location
)
if errorlevel 1 (
    echo.
    echo FAILED: dependency installation did not succeed on both indexes.
    echo Check network/proxy, then run this script again.
    pause
    exit /b 1
)
echo.
echo Done!
pause
