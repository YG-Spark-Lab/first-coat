@echo off
chcp 65001 >nul
setlocal
set "APP_DIR=%~dp0"

echo === FirstCoat Installer ===
echo.

:: Step 1: Detect Python runtime (system preferred, bundled as fallback)
echo [1/3] Detecting Python runtime...
set "RUNTIME_PY=%APP_DIR%runtime\python.exe"
if exist "%RUNTIME_PY%" (
    echo        OK - bundled runtime found
) else (
    echo        WARN: bundled runtime missing, will rely on system Python
)
where python >nul 2>&1
if %errorlevel% equ 0 (
    for /f "delims=" %%i in ('python -c "import numpy,trimesh,shapely,manifold3d;print('ok')" 2^>nul') do (
        if "%%i"=="ok" (
            echo        OK - system Python detected with all dependencies
            echo        Will use system Python at launch
            goto :step2
        )
    )
    :: NOTE: where python also matches the Microsoft Store app-execution alias,
    :: a WindowsApps python.exe stub that prints nothing to stdout. A hit here
    :: may be a real Python without dependencies, or nothing but the stub.
    :: Keep this echo paren-free: round parens inside a cmd block break parsing.
    echo        INFO - no usable system Python: dependencies missing, or Microsoft Store alias only
    echo        Will use bundled runtime at launch
) else (
    echo        INFO - no system Python found
    echo        Will use bundled runtime at launch
)
if not exist "%RUNTIME_PY%" (
    echo        ERROR: No usable Python available!
    pause
    exit /b 1
)

:step2

:: Step 2: Verify dependencies
echo [2/3] Checking dependencies...
"%APP_DIR%runtime\python.exe" -c "import numpy, trimesh, shapely, manifold3d" 2>nul
if %errorlevel% neq 0 (
    echo        Installing dependencies...
    "%APP_DIR%runtime\python.exe" -m pip install -r "%APP_DIR%requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn --no-warn-script-location
    :: NOTE: keyword form "if errorlevel 1" is deliberate. %errorlevel% inside a
    :: parenthesized block is expanded once when the block is parsed, i.e. before
    :: the mirror install ran, so "%errorlevel% neq 0" here is always true and the
    :: official-index fallback would run even after a successful Tsinghua install.
    if errorlevel 1 (
        echo        Tsinghua mirror failed, trying official...
        "%APP_DIR%runtime\python.exe" -m pip install -r "%APP_DIR%requirements.txt" --no-warn-script-location
    )
) else (
    echo        OK - all dependencies present
)

:: Step 3: Create shortcuts
echo [3/3] Creating shortcuts...
powershell -NoProfile -ExecutionPolicy Bypass -File "%APP_DIR%install.ps1"
:: Round 83: install.ps1 now leaves code 1 when a shortcut cannot be created
:: or verified. Surface that instead of printing the success banner. Keyword
:: form if errorlevel 1 is parse-safe inside a block (round 75 note above).
:: Keep the echo below paren-free: round parens inside a cmd block break it.
if errorlevel 1 (
    echo        ERROR: shortcut creation failed, see messages above
    pause
    exit /b 1
)

echo.
echo === Installation complete! ===
echo.
pause
