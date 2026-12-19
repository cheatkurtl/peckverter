# Peckverter bauen: PyInstaller (onedir) -> Engines dazulegen -> Inno-Setup-Installer
# Aufruf:  powershell -ExecutionPolicy Bypass -File tools\build.ps1
$ErrorActionPreference = 'Stop'
$src   = Split-Path $PSScriptRoot -Parent
$root  = Split-Path $src -Parent
$build = Join-Path $root 'build'
$stage = Join-Path $build 'stage'
$iscc  = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1

Push-Location $src
python tools\make_icon.py
python -m PyInstaller --noconfirm --clean --windowed --onedir --name Peckverter `
  --icon "$src\assets\peckverter.ico" --add-data "$src\assets;assets" `
  --collect-all customtkinter --collect-all tkinterdnd2 --collect-all pillow_heif `
  --distpath "$build\dist" --workpath "$build\work" --specpath "$build" main.py
Pop-Location

if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
Copy-Item "$build\dist\Peckverter" $stage -Recurse
robocopy (Join-Path $src 'engines') (Join-Path $stage 'engines') /E /NFL /NDL /NJH /NJS /NP | Out-Null

if ($iscc) {
  & $iscc /Q "/DStage=$stage" "/DAssets=$src\assets" "/O$root" (Join-Path $src 'installer\Peckverter.iss')
} else { Write-Warning 'Inno Setup 6 nicht gefunden – nur der Programmordner wurde gebaut.' }
