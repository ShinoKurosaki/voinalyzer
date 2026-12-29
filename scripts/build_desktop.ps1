$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== Step 1: Build Python Sidecar ===" -ForegroundColor Cyan
& .\scripts\build_sidecar.ps1

Write-Host "=== Step 2: Build Frontend ===" -ForegroundColor Cyan
Set-Location (Join-Path $Root "frontend")
npm run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }

Write-Host "=== Step 3: Build Tauri v2 Desktop App ===" -ForegroundColor Cyan
Set-Location $Root
.\frontend\node_modules\.bin\tauri.cmd build
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed" }

Write-Host "=== Build Complete! ===" -ForegroundColor Green
Write-Host "Portable EXE: src-tauri\target\release\voinalyzer-desktop.exe"
Write-Host "Installer(s): src-tauri\target\release\bundle\nsis\"
