$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$releaseVersion = 'v0.2.0-rc.2'
$portableDist = "dist-$releaseVersion"
$singleDist = "dist-single-$releaseVersion"

if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    py -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the build environment.' }
}
$taskPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $taskPython -m pip install --disable-pip-version-check -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Could not install build dependencies.' }

& $taskPython -m PyInstaller --noconfirm --clean --windowed --onedir --name DirectLane `
    --icon 'assets/directlane.ico' `
    --add-data 'routes.ps1;.' --add-data 'catalog.json;.' --add-data 'assets/directlane.ico;assets' `
    --add-data 'assets/engine-1.1.0.zip;.' `
    --distpath $portableDist --workpath build\onedir manager.pyw
if ($LASTEXITCODE -ne 0) { throw 'Portable build failed.' }

& $taskPython -m PyInstaller --noconfirm --clean --windowed --onefile --name DirectLane `
    --icon 'assets/directlane.ico' `
    --add-data 'routes.ps1;.' --add-data 'catalog.json;.' --add-data 'assets/directlane.ico;assets' `
    --add-data 'assets/engine-1.1.0.zip;.' `
    --distpath $singleDist --workpath build\single manager.pyw
if ($LASTEXITCODE -ne 0) { throw 'Single-file build failed.' }

Write-Host "Portable: $portableDist\DirectLane\DirectLane.exe"
Write-Host "Single file: $singleDist\DirectLane.exe"
