# Build MirzaBenevis portable Windows 10/11 x64 package (lean, cpu, or cuda variant)
# Pure ASCII for Windows PowerShell 5.1 compatibility.
# Usage:
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant lean
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant cpu
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant cuda

param(
    [ValidateSet("lean", "cpu", "cuda")]
    [string]$Variant = "lean",
    [string]$Version = "0.7.6",
    [switch]$SkipPipInstall
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# Remove legacy empty root __init__.py (from upstream pyTranscriber) if present,
# otherwise PyInstaller treats the project root folder "mirzabenevis\" as the package
# and fails to bundle mirzabenevis.core!
$LegacyInit = Join-Path $Root "__init__.py"
if (Test-Path $LegacyInit) {
    Remove-Item -Force $LegacyInit
    Write-Host "[OK] Removed legacy root __init__.py to prevent PyInstaller package shadowing." -ForegroundColor Yellow
}

Write-Host "=== Building MirzaBenevis v$Version ($Variant) ===" -ForegroundColor Cyan

# 1. Verify required runtime binaries and bundled TinyASR model pack
if (-not (Test-Path "$Root\bin\ffmpeg.exe")) {
    throw "Missing bin\ffmpeg.exe! Place a Windows x64 static ffmpeg.exe in .\bin\ before building."
}
if (-not (Test-Path "$Root\bin\tinyasr.dll")) {
    throw "Missing bin\tinyasr.dll! Run scripts\setup_tinyasr.ps1 first."
}
$TinyAsrModelDir = "$Root\bundled_models\asr\tinyasr-persian-en"
$HasTinyAsr = (Test-Path "$TinyAsrModelDir\models\fa.tzf.gz") -or (Test-Path "$TinyAsrModelDir\fa.tzf.gz")
if (-not $HasTinyAsr) {
    throw "Missing bundled TinyASR Persian model in $TinyAsrModelDir! Run scripts\setup_tinyasr.ps1 -ModelsOnly first."
}
if ($Variant -ne "lean" -and -not (Test-Path "$Root\bin\llama-server.exe")) {
    Write-Warning "bin\llama-server.exe not found (optional for local GGUF LLM proofreading)."
}

# 2. Install variant dependencies + PyInstaller (unless -SkipPipInstall)
if (-not $SkipPipInstall) {
    $ReqFile = if ($Variant -eq "lean") {
        "requirements-lean.txt"
    } elseif ($Variant -eq "cuda") {
        "requirements-cuda.txt"
    } else {
        "requirements-cpu.txt"
    }
    Write-Host "Installing dependencies from $ReqFile + pyinstaller ..." -ForegroundColor Yellow
    python -m pip install -r $ReqFile pyinstaller
}

# 3. Clean & build via PyInstaller with explicit variant env var
$env:MIRZABENEVIS_VARIANT = $Variant
if (Test-Path "$Root\build") { Remove-Item -Recurse -Force "$Root\build" }
if (Test-Path "$Root\dist")  { Remove-Item -Recurse -Force "$Root\dist" }

pyinstaller --noconfirm --clean packaging\mirzabenevis.spec

# 4. Pre-ship sanity checks on dist\MirzaBenevis
$DistDir = "$Root\dist\MirzaBenevis"
$VcRuntime = Get-ChildItem -Path $DistDir -Recurse -Filter "vcruntime140*.dll" -ErrorAction SilentlyContinue
if ($VcRuntime) {
    Write-Host "[OK] Bundled VC++ runtime DLL(s) detected." -ForegroundColor Green
} else {
    Write-Warning "vcruntime140.dll not found inside dist\MirzaBenevis. Target PCs may need Microsoft VC++ Redistributable."
}

# 5. Package portable ZIP and report size
$ZipName = "MirzaBenevis-v$Version-win64-$Variant.zip"
$ZipPath = "$Root\dist\$ZipName"
Compress-Archive -Path "$DistDir\*" -DestinationPath $ZipPath -Force

$SizeMB = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
Write-Host "Done! Portable build created: $ZipPath ($SizeMB MB)" -ForegroundColor Green
