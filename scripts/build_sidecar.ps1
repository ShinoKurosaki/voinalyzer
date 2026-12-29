$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "[1/3] Generating Voinalyzer app icons..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe .\scripts\generate_icon.py

Write-Host "[2/3] Building standalone Python Sidecar with PyInstaller..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path ".\src-tauri\binaries" | Out-Null

$ProtocolSrc = Join-Path $Root "protocols\mandarin_90s.json"
.\.venv\Scripts\pyinstaller.exe `
    --noconfirm `
    --clean `
    --onefile `
    --name "voinalyzer-engine-x86_64-pc-windows-msvc" `
    --distpath ".\src-tauri\binaries" `
    --workpath ".\build\pyinstaller" `
    --specpath ".\build\pyinstaller" `
    --add-data "${ProtocolSrc};protocols" `
    --collect-all _soundfile_data `
    --collect-binaries onnxruntime `
    --hidden-import uvicorn.logging `
    --hidden-import uvicorn.loops.auto `
    --hidden-import uvicorn.protocols.http.auto `
    --hidden-import uvicorn.protocols.websockets.auto `
    --hidden-import uvicorn.protocols.websockets.websockets_impl `
    --hidden-import uvicorn.lifespan.on `
    --hidden-import multipart `
    --exclude-module pytest `
    --exclude-module httpx `
    --exclude-module tkinter `
    --exclude-module matplotlib `
    .\src\voinalyzer\sidecar_main.py

$SidecarExe = Join-Path $Root "src-tauri\binaries\voinalyzer-engine-x86_64-pc-windows-msvc.exe"
if (-not (Test-Path $SidecarExe)) {
    throw "Sidecar build failed: $SidecarExe not found"
}
$SizeMB = [math]::Round((Get-Item $SidecarExe).Length / 1MB, 1)
Write-Host "[3/3] Sidecar ready: $SidecarExe ($SizeMB MB)" -ForegroundColor Green
