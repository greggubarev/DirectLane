$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$releaseVersion = 'v0.2.0-rc.4'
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
    --add-data 'THIRD_PARTY_NOTICES.md;.' --add-data 'LICENSE-LGPL-3.0.txt;.' --add-data 'LICENSE-PSUTIL-BSD-3.txt;.' `
    --collect-binaries pydivert `
    --distpath $portableDist --workpath build\onedir manager.pyw
if ($LASTEXITCODE -ne 0) { throw 'Portable build failed.' }

& $taskPython -m PyInstaller --noconfirm --clean --windowed --onefile --name DirectLane `
    --icon 'assets/directlane.ico' `
    --add-data 'routes.ps1;.' --add-data 'catalog.json;.' --add-data 'assets/directlane.ico;assets' `
    --add-data 'THIRD_PARTY_NOTICES.md;.' --add-data 'LICENSE-LGPL-3.0.txt;.' --add-data 'LICENSE-PSUTIL-BSD-3.txt;.' `
    --collect-binaries pydivert `
    --distpath $singleDist --workpath build\single manager.pyw
if ($LASTEXITCODE -ne 0) { throw 'Single-file build failed.' }

$noticeFiles = @('README.md', 'CHANGELOG.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md',
                 'LICENSE-LGPL-3.0.txt', 'LICENSE-PSUTIL-BSD-3.txt')
foreach ($name in $noticeFiles) {
    Copy-Item -LiteralPath $name -Destination (Join-Path $portableDist 'DirectLane') -Force
}
$portableZip = Join-Path $portableDist "DirectLane-$releaseVersion-windows-portable.zip"
Compress-Archive -LiteralPath (Join-Path $portableDist 'DirectLane') -DestinationPath $portableZip -Force

$singlePackage = Join-Path $singleDist 'package'
New-Item -ItemType Directory -Path $singlePackage -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $singleDist 'DirectLane.exe') -Destination $singlePackage -Force
foreach ($name in $noticeFiles) {
    Copy-Item -LiteralPath $name -Destination $singlePackage -Force
}
$singleZip = Join-Path $singleDist "DirectLane-$releaseVersion-windows-single-file.zip"
Compress-Archive -Path (Join-Path $singlePackage '*') -DestinationPath $singleZip -Force

Write-Host "Portable: $portableDist\DirectLane\DirectLane.exe"
Write-Host "Single file: $singleDist\DirectLane.exe"
Write-Host "Archives: $portableZip, $singleZip"
