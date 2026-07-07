<#
Builds YT2MP3.exe as a single-file Windows executable.
Run from anywhere; paths are resolved relative to this script's project root.
#>
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Host "Creating virtual environment..."
    python -m venv (Join-Path $root ".venv")
}

Write-Host "Installing dependencies..."
& $venvPython -m pip install --upgrade pip | Out-Null
& $venvPython -m pip install -r (Join-Path $root "requirements.txt")

$ffmpegDir = Join-Path $root "ffmpeg"
$ffmpegExe = Join-Path $ffmpegDir "ffmpeg.exe"

if (-not (Test-Path $ffmpegExe)) {
    Write-Host "Downloading ffmpeg (gyan.dev essentials build)..."
    $zipPath = Join-Path $root "ffmpeg-essentials.zip"
    $extractPath = Join-Path $root "ffmpeg-extract"
    Invoke-WebRequest -Uri "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $zipPath

    Expand-Archive -Path $zipPath -DestinationPath $extractPath -Force
    $found = Get-ChildItem -Path $extractPath -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
    if (-not $found) {
        throw "ffmpeg.exe not found inside downloaded archive."
    }
    New-Item -ItemType Directory -Force -Path $ffmpegDir | Out-Null
    Copy-Item $found.FullName -Destination $ffmpegExe -Force

    Remove-Item $zipPath -Force
    Remove-Item $extractPath -Recurse -Force
    Write-Host "ffmpeg.exe ready at $ffmpegExe"
} else {
    Write-Host "ffmpeg.exe already present, skipping download."
}

$iconPath = Join-Path $root "app\assets\icon.ico"
if (-not (Test-Path $iconPath)) {
    Write-Host "Generating app icon..."
    & $venvPython (Join-Path $root "build\generate_icon.py")
}

Write-Host "Running PyInstaller..."
& $venvPython -m PyInstaller `
    --noconfirm `
    --onefile `
    --windowed `
    --name "YT2MP3" `
    --icon "$iconPath" `
    --add-binary "$ffmpegExe;ffmpeg" `
    --add-data "$iconPath;assets" `
    (Join-Path $root "app\main.py")

Write-Host ""
Write-Host "Build complete: $root\dist\YT2MP3.exe"
