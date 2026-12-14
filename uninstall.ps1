# FirstCoat uninstall script - removes shortcuts only

$desktop = [Environment]::GetFolderPath('Desktop')
Remove-Item "$desktop\FirstCoat.lnk" -ErrorAction SilentlyContinue

$programs = [Environment]::GetFolderPath('Programs')
Remove-Item "$programs\FirstCoat.lnk" -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "FirstCoat uninstalled (shortcuts removed)." -ForegroundColor Green
Write-Host "To remove the program files, delete this folder manually."
Write-Host ""
