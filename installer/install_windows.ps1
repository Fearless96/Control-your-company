# Control your Company - Windows installer
# Installs for the current user only (no administrator rights needed).
$ErrorActionPreference = "Stop"
$AppName  = "Control your Company"
$Files    = Split-Path $PSScriptRoot -Parent          # ...\files
$Dest     = Join-Path $env:LOCALAPPDATA "ControlYourCompany"
$Version  = (Get-Content (Join-Path $Files "game\VERSION")).Trim()

Write-Host ""
Write-Host "=== $AppName $Version - installer ===" -ForegroundColor Cyan
Write-Host "Install folder: $Dest"
Write-Host ""

function Find-Python {
    $candidates = @()
    foreach ($cmd in @("py", "python", "python3")) {
        $c = Get-Command $cmd -ErrorAction SilentlyContinue
        if ($c) { $candidates += $c.Source }
    }
    $candidates += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
    $candidates += Get-ChildItem "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
    foreach ($exe in $candidates) {
        if ($exe -like "*WindowsApps*") { continue }   # Microsoft Store stub, not a real Python
        try {
            $pyArgs = @()
            if ((Split-Path $exe -Leaf) -eq "py.exe") { $pyArgs = @("-3") }
            $real = & $exe @pyArgs -c "import sys; print(sys.executable if sys.version_info >= (3,7) else '')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $real) { return $real.Trim() }
        } catch {}
    }
    return $null
}

$Python = Find-Python
if (-not $Python) {
    Write-Host "Python 3 is needed to run the game and was not found." -ForegroundColor Yellow
    $answer = Read-Host "Install Python 3.12 now (free, from python.org)? (Y/n)"
    if ($answer -eq "n") { Write-Host "Install Python from https://www.python.org and run this installer again."; exit 1 }
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "Installing Python with winget..."
        winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    } else {
        $url = "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe"
        $tmp = Join-Path $env:TEMP "python-installer.exe"
        Write-Host "Downloading Python from python.org..."
        Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing
        Write-Host "Installing Python (this can take a minute)..."
        Start-Process -FilePath $tmp -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1" -Wait
        Remove-Item $tmp -ErrorAction SilentlyContinue
    }
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $Python = Find-Python
    if (-not $Python) { Write-Host "Python installation failed. Install it from https://www.python.org and try again." -ForegroundColor Red; exit 1 }
}
Write-Host "Using Python: $Python" -ForegroundColor Green

# copy the game
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item -Path (Join-Path $Files "game\*") -Destination $Dest -Recurse -Force
Copy-Item -Path (Join-Path $Files "installer\uninstall_windows.*") -Destination $Dest -Force

# launcher
$launcher = Join-Path $Dest "Control your Company.bat"
@"
@echo off
title Control your Company
cd /d "%~dp0"
if exist "$Python" (
  "$Python" main.py %*
) else (
  py -3 main.py %* || python main.py %*
)
if errorlevel 1 pause
"@ | Set-Content -Path $launcher -Encoding ASCII

# shortcuts
$shell = New-Object -ComObject WScript.Shell
$startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "$AppName"
New-Item -ItemType Directory -Force -Path $startMenu | Out-Null
foreach ($lnkPath in @((Join-Path ([Environment]::GetFolderPath("Desktop")) "$AppName.lnk"), (Join-Path $startMenu "$AppName.lnk"))) {
    $lnk = $shell.CreateShortcut($lnkPath)
    $lnk.TargetPath = $launcher
    $lnk.WorkingDirectory = $Dest
    $lnk.IconLocation = "$env:SystemRoot\System32\imageres.dll,109"
    $lnk.Description = "Run your own technical installation company"
    $lnk.Save()
}
$un = $shell.CreateShortcut((Join-Path $startMenu "Uninstall $AppName.lnk"))
$un.TargetPath = Join-Path $Dest "uninstall_windows.bat"
$un.WorkingDirectory = $Dest
$un.Save()

# register in "Apps & features" so it can be removed from Windows settings too
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ControlYourCompany"
New-Item -Path $key -Force | Out-Null
Set-ItemProperty -Path $key -Name "DisplayName" -Value $AppName
Set-ItemProperty -Path $key -Name "DisplayVersion" -Value $Version
Set-ItemProperty -Path $key -Name "Publisher" -Value "Fearless96"
Set-ItemProperty -Path $key -Name "InstallLocation" -Value $Dest
Set-ItemProperty -Path $key -Name "UninstallString" -Value "`"$Dest\uninstall_windows.bat`""
Set-ItemProperty -Path $key -Name "NoModify" -Value 1 -Type DWord
Set-ItemProperty -Path $key -Name "NoRepair" -Value 1 -Type DWord

Write-Host ""
Write-Host "Installed! Start '$AppName' from your desktop or Start menu." -ForegroundColor Green
Write-Host "The game updates itself automatically from GitHub when a new version is released."
$run = Read-Host "Start the game now? (Y/n)"
if ($run -ne "n") { Start-Process -FilePath $launcher -WorkingDirectory $Dest }
