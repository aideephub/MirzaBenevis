# MirzaBenevis - TinyASR One-Command Windows Setup (v0.7.0)
# License: GPL-3.0-or-later
# Pure ASCII for 100% compatibility with Windows PowerShell 5.1 and PowerShell 7.
#
# What this script does:
#   1. Downloads TelegramMessenger/TinyASR Persian pack (~38 MB total):
#      - models/fa.tzf.gz          (35.8 MB - dedicated Persian model)
#      - models/silero_vad.onnx.gz (1.94 MB - Silero VAD)
#      - models/tinypar.tpar.gz    (715 KB  - automatic paragraph splitter)
#      into .\bundled_models\asr\tinyasr-persian-en\models\
#   2. Builds .\bin\tinyasr.dll from https://github.com/dkaraush/tinyasr (if Rust/Cargo is installed)
#      using: cargo rustc --release --features c-api --crate-type cdylib
#
# Usage (from MirzaBenevis root folder in PowerShell):
#   powershell -ExecutionPolicy Bypass -File scripts\setup_tinyasr.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\setup_tinyasr.ps1 -ModelsOnly
#   powershell -ExecutionPolicy Bypass -File scripts\setup_tinyasr.ps1 -SkipModels

param(
    [switch]$ModelsOnly,
    [switch]$SkipModels
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$RootDir = Split-Path -Parent $PSScriptRoot
$BinDir = Join-Path $RootDir "bin"
$ModelsDir = Join-Path $RootDir "bundled_models\asr\tinyasr-persian-en\models"

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
New-Item -ItemType Directory -Force -Path $ModelsDir | Out-Null

if (-not $SkipModels) {
    Write-Host ""
    Write-Host "[1/2] Downloading TinyASR Persian model pack (~38 MB)..." -ForegroundColor Cyan
    $BaseUrl = "https://huggingface.co/TelegramMessenger/TinyASR/resolve/main/models"
    $Files = @(
        "fa.tzf.gz",
        "silero_vad.onnx.gz",
        "tinypar.tpar.gz"
    )
    $CurlExe = Get-Command curl.exe -ErrorAction SilentlyContinue
    foreach ($f in $Files) {
        $Dest = Join-Path $ModelsDir $f
        if ((Test-Path $Dest) -and ((Get-Item $Dest).Length -gt 0)) {
            Write-Host "  [OK] Already present: $f" -ForegroundColor Green
            continue
        }
        $Url = "$BaseUrl/${f}"
        Write-Host "  [DL] Downloading $f ..."
        if ($CurlExe) {
            & curl.exe -fL --retry 3 --retry-delay 2 -o $Dest $Url
            if ($LASTEXITCODE -ne 0) {
                throw "curl.exe failed downloading $Url (exit $LASTEXITCODE)"
            }
        } else {
            Invoke-WebRequest -Uri $Url -OutFile $Dest -UseBasicParsing
        }
        $SizeKB = [math]::Round(((Get-Item $Dest).Length / 1KB), 1)
        Write-Host "  [OK] Saved $f ($SizeKB KB)" -ForegroundColor Green
    }
}

if (-not $ModelsOnly) {
    Write-Host ""
    Write-Host "[2/2] Building bin\tinyasr.dll from dkaraush/tinyasr..." -ForegroundColor Cyan
    $DllDest = Join-Path $BinDir "tinyasr.dll"
    if (Test-Path $DllDest) {
        Write-Host "  [OK] bin\tinyasr.dll already exists. Delete it first if you want to rebuild." -ForegroundColor Green
    } else {
        $Cargo = Get-Command cargo -ErrorAction SilentlyContinue
        $Git = Get-Command git -ErrorAction SilentlyContinue
        if (-not $Cargo) {
            Write-Host "  [!] Rust (cargo) not found on PATH." -ForegroundColor Yellow
            Write-Host "      Option A: Install Rust from https://rustup.rs/ (or: winget install Rustlang.Rustup)," -ForegroundColor Yellow
            Write-Host "                reopen PowerShell, and run: powershell -ExecutionPolicy Bypass -File scripts\setup_tinyasr.ps1 -SkipModels" -ForegroundColor Yellow
            Write-Host "      Option B: Build tinyasr.dll via GitHub Actions (.github\workflows\build-tinyasr-dll.yml)" -ForegroundColor Yellow
            Write-Host "                and place tinyasr.dll at: $DllDest" -ForegroundColor Yellow
            exit 1
        }
        if (-not $Git) {
            Write-Host "  [!] Git not found on PATH. Install Git for Windows and re-run." -ForegroundColor Yellow
            exit 1
        }

        $BuildTmp = Join-Path $env:TEMP "mirzabenevis_tinyasr_build"
        if (Test-Path $BuildTmp) {
            Write-Host "  Updating cached tinyasr repo..."
            Push-Location $BuildTmp
            git pull --ff-only
            Pop-Location
        } else {
            Write-Host "  Sparse-cloning https://github.com/dkaraush/tinyasr (Rust source only, <2 MB)..."
            git clone --depth 1 --filter=blob:none --no-checkout https://github.com/dkaraush/tinyasr.git $BuildTmp
            Push-Location $BuildTmp
            git sparse-checkout set --no-cone /src/ /include/ /Cargo.toml /Cargo.lock /build.rs
            git checkout
            Pop-Location
        }

        Push-Location $BuildTmp
        try {
            Write-Host "  Compiling tinyasr.dll (release + c-api + cdylib)..."
            cargo rustc --release --features c-api --crate-type cdylib
            $BuiltDll = Join-Path $BuildTmp "target\release\tinyasr.dll"
            if (-not (Test-Path $BuiltDll)) {
                throw "Build succeeded but target\release\tinyasr.dll was not found!"
            }
            Copy-Item -Force $BuiltDll $DllDest
            Write-Host "  [OK] Installed $DllDest" -ForegroundColor Green
        } finally {
            Pop-Location
        }
    }
}

Write-Host ""
Write-Host "All set! Launch MirzaBenevis - TinyASR Persian is ready offline." -ForegroundColor Green
