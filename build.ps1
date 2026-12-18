# Build the single-file Windows executable into dist\ (see doumi.spec for the settings).
#   powershell -ExecutionPolicy Bypass -File build.ps1
# This file is kept ASCII-only on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r requirements.txt pyinstaller
& $py -m PyInstaller --noconfirm --clean doumi.spec
if ($LASTEXITCODE -ne 0) { throw "Build failed." }
Write-Host "Done. The executable is in the dist folder."
