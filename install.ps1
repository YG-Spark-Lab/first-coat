# FirstCoat install script — creates desktop/start-menu shortcuts
$AppDir = $PSScriptRoot

$ws = New-Object -ComObject WScript.Shell

$desktop = [Environment]::GetFolderPath('Desktop')
$lnk = $ws.CreateShortcut("$desktop\FirstCoat.lnk")
$lnk.TargetPath = "$AppDir\run.bat"
$lnk.WorkingDirectory = $AppDir
$lnk.Description = "FirstCoat — First-Layer Adhesion Film Generator"
$lnk.Save()

$programs = [Environment]::GetFolderPath('Programs')
$lnk2 = $ws.CreateShortcut("$programs\FirstCoat.lnk")
$lnk2.TargetPath = "$AppDir\run.bat"
$lnk2.WorkingDirectory = $AppDir
$lnk2.Save()

Write-Host ""
Write-Host "Done! Desktop shortcut created." -ForegroundColor Green
Write-Host ""
