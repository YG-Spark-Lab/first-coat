@echo off
chcp 65001 >nul
rem Prefer system Python; fall back to the bundled runtime when dependencies are missing
where python >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0firstcoat.py"
) else (
    "%~dp0runtime\python.exe" "%~dp0firstcoat.py"
)
