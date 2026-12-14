# FirstCoat install script - creates desktop/start-menu shortcuts
# Round 83: failure reporting. Before this, a failed Save() killed the script
# with an uncaught COM error while the process still left with code 0 (an
# uncaught terminating error does not set a non-zero exit code in PowerShell),
# so install.bat printed "Installation complete!" with no shortcut created.
# Each shortcut is now verified on disk and any failure leaves with code 1.
$AppDir = $PSScriptRoot
$Target = Join-Path $AppDir 'run.bat'

if (-not (Test-Path $Target)) {
    Write-Host "ERROR: launcher not found: $Target" -ForegroundColor Red
    Write-Host "The app folder looks incomplete; re-download or copy it fully, then re-run."
    exit 1
}

$ws = New-Object -ComObject WScript.Shell

$folders = @(
    [Environment]::GetFolderPath('Desktop'),
    [Environment]::GetFolderPath('Programs')
)

$failed = 0
foreach ($folder in $folders) {
    $path = Join-Path $folder 'FirstCoat.lnk'
    try {
        $lnk = $ws.CreateShortcut($path)
        $lnk.TargetPath = $Target
        $lnk.WorkingDirectory = $AppDir
        $lnk.Description = 'FirstCoat - First-Layer Adhesion Film Generator'
        $lnk.Save()
        if (-not (Test-Path $path)) { throw 'shortcut file missing after save' }
        Write-Host "OK: $path"
    } catch {
        $failed += 1
        Write-Host "FAILED: $path" -ForegroundColor Red
        Write-Host "         $($_.Exception.Message)"
    }
}

if ($failed -gt 0) {
    Write-Host ""
    Write-Host "Shortcut installation failed for $failed of $($folders.Count) locations." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Done! Desktop and start-menu shortcuts created." -ForegroundColor Green
Write-Host ""
exit 0
