@echo off
title Control your Company - Installer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\installer\install_windows.ps1"
pause
