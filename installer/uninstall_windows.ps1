# Control your Company - Windows uninstaller
$AppName = "Control your Company"
$Dest    = Join-Path $env:LOCALAPPDATA "ControlYourCompany"
$Saves   = Join-Path $env:APPDATA "ControlYourCompany"

Write-Host ""
Write-Host "=== Uninstall $AppName ===" -ForegroundColor Cyan
$ok = Read-Host "Remove $AppName from this computer? (y/N)"
if ($ok -ne "y") { Write-Host "Nothing was removed."; Read-Host "Press Enter to close"; exit 0 }

Remove-Item (Join-Path ([Environment]::GetFolderPath("Desktop")) "$AppName.lnk") -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath("Programs")) "$AppName") -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ControlYourCompany" -Recurse -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500
Remove-Item $Dest -Recurse -Force -ErrorAction SilentlyContinue

if (Test-Path $Saves) {
    $del = Read-Host "Also delete your saved games and settings in $Saves ? (y/N)"
    if ($del -eq "y") { Remove-Item $Saves -Recurse -Force -ErrorAction SilentlyContinue; Write-Host "Saved games deleted." }
    else { Write-Host "Your saved games were kept." }
}
Write-Host "$AppName has been uninstalled." -ForegroundColor Green
Read-Host "Press Enter to close"
