<# 
.SYNOPSIS
    Build script for Audio Auto-Mute Guardian Windows Installer
.DESCRIPTION
    Builds the standalone executable with PyInstaller and compiles the NSIS installer.
.PARAMETER Version
    Version string for the installer (default: 1.0.0)
.PARAMETER SkipPyInstaller
    Skip PyInstaller build step (use existing dist/AudioAutoMute.exe)
.PARAMETER SkipNSIS
    Skip NSIS compilation step
.PARAMETER Clean
    Clean build directories before building
.EXAMPLE
    .\build.ps1 -Version "1.0.1"
.EXAMPLE
    .\build.ps1 -Clean
.EXAMPLE
    .\build.ps1 -SkipPyInstaller
#>

param(
    [string]$Version = "1.0.0",
    [switch]$SkipPyInstaller,
    [switch]$SkipNSIS,
    [switch]$Clean
)

$ErrorActionPreference = "Stop"

# Add NSIS to PATH
$env:PATH = "C:\Program Files (x86)\NSIS;C:\Program Files\NSIS;$env:PATH"

# Paths
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$DistDir = Join-Path $ProjectRoot "dist"
$BuildDir = Join-Path $ProjectRoot "build"
$InstallerDir = Join-Path $ProjectRoot "installer"
$NSISScript = Join-Path $InstallerDir "AudioAutoMute.nsi"
$OutputExe = "AudioAutoMute_Setup_v$Version.exe"

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "Audio Auto-Mute Guardian Build Script" -ForegroundColor Cyan
Write-Host "Version: $Version" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan

# Clean step
if ($Clean) {
    Write-Host "`nCleaning build directories..." -ForegroundColor Yellow
    if (Test-Path $DistDir) { Remove-Item -Recurse -Force $DistDir }
    if (Test-Path $BuildDir) { Remove-Item -Recurse -Force $BuildDir }
    if (Test-Path (Join-Path $ProjectRoot $OutputExe)) { Remove-Item -Force (Join-Path $ProjectRoot $OutputExe) }
    Write-Host "Clean complete." -ForegroundColor Green
}

# Step 1: Build executable with PyInstaller
if (-not $SkipPyInstaller) {
    Write-Host "`n[1/3] Building standalone executable with PyInstaller..." -ForegroundColor Yellow
    
    # Ensure dependencies are installed
    Write-Host "Installing/updating dependencies..." -ForegroundColor Gray
    pip install -e .[dev] --quiet
    
    # Run PyInstaller
    Write-Host "Running PyInstaller..." -ForegroundColor Gray
    $pyinstallerArgs = @(
        "--clean"
        "--distpath", $DistDir
        "--workpath", $BuildDir
        "pyproject.toml"
    )
    
    $result = & pyinstaller @pyinstallerArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Error "PyInstaller failed with exit code $LASTEXITCODE"
        exit 1
    }
    
    # Verify executable exists
    $exePath = Join-Path $DistDir "AudioAutoMute.exe"
    if (-not (Test-Path $exePath)) {
        Write-Error "Executable not found at $exePath"
        exit 1
    }
    
    $exeSize = [math]::Round((Get-Item $exePath).Length / 1MB, 2)
    Write-Host "Executable built: $exePath ($exeSize MB)" -ForegroundColor Green
} else {
    Write-Host "`n[1/3] Skipping PyInstaller build (using existing executable)..." -ForegroundColor Yellow
    $exePath = Join-Path $DistDir "AudioAutoMute.exe"
    if (-not (Test-Path $exePath)) {
        Write-Error "Executable not found at $exePath. Run without -SkipPyInstaller first."
        exit 1
    }
}

# Step 2: Verify NSIS is available
Write-Host "`n[2/3] Checking NSIS..." -ForegroundColor Yellow
try {
    $nsisVersion = & makensis /VERSION
    Write-Host "NSIS found: $nsisVersion" -ForegroundColor Green
} catch {
    Write-Error "NSIS (makensis) not found in PATH. Install NSIS or add to PATH."
    Write-Host "Expected locations: C:\Program Files (x86)\NSIS\makensis.exe or C:\Program Files\NSIS\makensis.exe" -ForegroundColor Red
    exit 1
}

# Step 3: Compile NSIS installer
if (-not $SkipNSIS) {
    Write-Host "`n[3/3] Compiling NSIS installer..." -ForegroundColor Yellow
    
    $nsisArgs = @(
        "/DVERSION=$Version"
        "/DOUTPUT=$OutputExe"
        $NSISScript
    )
    
    Write-Host "Running: makensis $nsisArgs" -ForegroundColor Gray
    $result = & makensis @nsisArgs
    
    if ($LASTEXITCODE -ne 0) {
        Write-Error "NSIS compilation failed with exit code $LASTEXITCODE"
        exit 1
    }
    
    $installerPath = Join-Path $ProjectRoot $OutputExe
    if (Test-Path $installerPath) {
        $installerSize = [math]::Round((Get-Item $installerPath).Length / 1MB, 2)
        Write-Host "Installer created: $installerPath ($installerSize MB)" -ForegroundColor Green
    } else {
        Write-Error "Installer not found at expected location: $installerPath"
        exit 1
    }
} else {
    Write-Host "`n[3/3] Skipping NSIS compilation..." -ForegroundColor Yellow
}

Write-Host "`n============================================" -ForegroundColor Cyan
Write-Host "Build completed successfully!" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "Executable: $exePath" -ForegroundColor Gray
if (-not $SkipNSIS) {
    Write-Host "Installer:  $installerPath" -ForegroundColor Gray
}
Write-Host "`nTo test the installer, run:" -ForegroundColor Gray
Write-Host "  $installerPath" -ForegroundColor Gray