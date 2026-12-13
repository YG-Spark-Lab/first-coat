@echo off
chcp 65001 >nul
rem English edition launcher. Prefer system Python; fall back to the bundled runtime.
where python >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0firstcoat_en.py"
) else (
    "%~dp0runtime\python.exe" "%~dp0firstcoat_en.py"
)
