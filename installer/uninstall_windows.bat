@echo off
title Control your Company - Uninstaller
set "SRC=%~dp0uninstall_windows.ps1"
if not exist "%SRC%" set "SRC=%~dp0files\installer\uninstall_windows.ps1"
copy /y "%SRC%" "%TEMP%\cyc_uninstall.ps1" >nul
cd /d "%TEMP%" & powershell -NoProfile -ExecutionPolicy Bypass -File "%TEMP%\cyc_uninstall.ps1" & exit
