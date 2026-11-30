# Builds dist\ImmersionVault.exe (single file, no console window).
# Run from the project root:  powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
# Build caches go to %TEMP% so OneDrive doesn't sync them.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
$work = Join-Path $env:TEMP "immersionvault-build"
New-Item -ItemType Directory -Force $work | Out-Null

$env:PYTHONPATH = $root
& $py packaging\make_icon.py (Join-Path $work "ImmersionVault.ico")
if ($LASTEXITCODE -ne 0) { throw "icon generation failed" }

& $py -m PyInstaller `
    --noconfirm --clean --onefile --noconsole `
    --name ImmersionVault `
    --icon (Join-Path $work "ImmersionVault.ico") `
    --paths $root `
    --workpath (Join-Path $work "build") `
    --specpath $work `
    --distpath (Join-Path $root "dist") `
    --exclude-module tkinter `
    --exclude-module pytest `
    packaging\launcher.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$exe = Join-Path $root "dist\ImmersionVault.exe"
"{0}  ({1:N0} MB)" -f $exe, ((Get-Item $exe).Length / 1MB)
