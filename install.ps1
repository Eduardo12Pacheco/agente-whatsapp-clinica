#Requires -Version 7.0
<#
.SYNOPSIS
    User-local installer for the clinic-wa Windows release bundles (S78, T21).

.DESCRIPTION
    Downloads clinic-wa-<version>-windows-x64.zip from a GitHub release, verifies
    its SHA-256 against SHA256SUMS, installs it under the user profile and adds a
    clinic-wa.cmd launcher. The data directory is never removed.

.PARAMETER Check
    Verify prerequisites and print the detected bundle; install nothing.

.PARAMETER Uninstall
    Remove the installed bundle and launcher (the data directory is kept).

.PARAMETER NoPlatformCheck
    Allow a full install on a non-Windows host (test/CI seam).
#>
[CmdletBinding()]
param(
    [switch]$Check,
    [switch]$Uninstall,
    [switch]$NoPlatformCheck,
    [string]$Version = $env:CLINIC_INSTALL_VERSION,
    [string]$BaseUrl = $env:CLINIC_INSTALL_BASE_URL,
    [string]$InstallDir = $env:CLINIC_INSTALL_DIR,
    [string]$BinDir = $env:CLINIC_INSTALL_BIN_DIR
)

$ErrorActionPreference = "Stop"

if (-not $Version) { $Version = "0.1.0" }
$Version = $Version.TrimStart("v")

$isWindowsHost = $IsWindows -or ($env:OS -eq "Windows_NT")

if (-not $InstallDir) {
    $InstallDir = Join-Path ([Environment]::GetFolderPath("LocalApplicationData")) "clinic-wa"
}
if (-not $BinDir) { $BinDir = Join-Path $InstallDir "bin" }
if (-not $BaseUrl) {
    $BaseUrl = "https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/download/v$Version"
}
$BaseUrl = $BaseUrl.TrimEnd("/")

$Archive = "clinic-wa-$Version-windows-x64.zip"
$ArchiveUrl = "$BaseUrl/$Archive"
$SumsUrl = "$BaseUrl/SHA256SUMS"

function Fail([string]$Message) {
    Write-Error $Message
    exit 1
}

function Ensure-Launcher {
    New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
    $launcher = Join-Path $BinDir "clinic-wa.cmd"
    $content = "@echo off`r`n`"$InstallDir\clinic-wa.exe`" %*`r`n"
    Set-Content -LiteralPath $launcher -Value $content -Encoding ASCII
}

function Get-ReleaseFile([string]$Url, [string]$Destination) {
    if ($Url.StartsWith("file://")) {
        $local = ([System.Uri]$Url).LocalPath
        Copy-Item -LiteralPath $local -Destination $Destination
    }
    else {
        Invoke-WebRequest -Uri $Url -OutFile $Destination -UseBasicParsing
    }
}

if ($Check) {
    Write-Host "Prerequisites:"
    if ($PSVersionTable.PSVersion.Major -lt 7) {
        Fail "PowerShell 7 or newer is required."
    }
    Write-Host "  PowerShell: $($PSVersionTable.PSVersion)"
    if ($null -eq (Get-Command Expand-Archive -ErrorAction SilentlyContinue)) {
        Fail "Expand-Archive is required."
    }
    Write-Host "  Expand-Archive: found"
    if ($null -eq (Get-Command Get-FileHash -ErrorAction SilentlyContinue)) {
        Fail "Get-FileHash is required."
    }
    Write-Host "  Get-FileHash: found"
    $architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture
    Write-Host "  architecture: $architecture"
    if (-not $isWindowsHost) {
        Write-Host "  platform: non-Windows host detected; this installer targets Windows x64."
    }
    Write-Host "  bundle: $Archive"
    Write-Host "Prerequisites OK. Run install.ps1 without -Check on Windows x64 to install."
    exit 0
}

if ($Uninstall) {
    $launcher = Join-Path $BinDir "clinic-wa.cmd"
    if (Test-Path -LiteralPath $launcher) {
        Remove-Item -LiteralPath $launcher -Force
        Write-Host "Removed launcher $launcher"
    }
    if (Test-Path -LiteralPath $InstallDir) {
        Remove-Item -LiteralPath $InstallDir -Recurse -Force
        Write-Host "Removed bundle $InstallDir"
    }
    $dataDir = if ($env:CLINIC_HOME) { $env:CLINIC_HOME } else { "(user data directory)" }
    Write-Host "clinic-wa uninstalled. Data directory $dataDir was kept."
    exit 0
}

if (-not $isWindowsHost -and -not $NoPlatformCheck -and $env:CLINIC_INSTALL_ALLOW_NON_WINDOWS -ne "1") {
    Fail "This installer targets Windows x64. Use -NoPlatformCheck only for tests."
}

$architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture
if ($isWindowsHost -and $architecture -ne [System.Runtime.InteropServices.Architecture]::X64) {
    Fail "Unsupported architecture: $architecture (Windows x64 is required)."
}

$marker = Join-Path $InstallDir ".clinic-wa-version"
if ((Test-Path -LiteralPath $marker) -and ((Get-Content -LiteralPath $marker -Raw).Trim() -eq $Version)) {
    Ensure-Launcher
    Write-Host "clinic-wa $Version ya está instalada en $InstallDir"
    exit 0
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("clinic-wa-install-" + [System.Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
try {
    $sumsPath = Join-Path $tmp "SHA256SUMS"
    $archivePath = Join-Path $tmp $Archive
    Write-Host "Downloading $Archive ..."
    Get-ReleaseFile $SumsUrl $sumsPath
    Get-ReleaseFile $ArchiveUrl $archivePath

    $line = Get-Content -LiteralPath $sumsPath |
        Where-Object { ($_ -split '\s+')[1] -eq $Archive } |
        Select-Object -First 1
    if (-not $line) { Fail "SHA256SUMS does not list $Archive" }
    $expected = ($line -split '\s+')[0].ToLowerInvariant()
    $actual = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($expected -ne $actual) {
        Fail "checksum mismatch for $Archive (expected $expected, got $actual)"
    }

    $extractDir = Join-Path $tmp "extract"
    Expand-Archive -LiteralPath $archivePath -DestinationPath $extractDir -Force
    $source = Join-Path $extractDir "clinic-wa"
    if (-not (Test-Path -LiteralPath (Join-Path $source "clinic-wa.exe"))) {
        Fail "bundle does not contain clinic-wa/clinic-wa.exe"
    }

    if (Test-Path -LiteralPath $InstallDir) { Remove-Item -LiteralPath $InstallDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $InstallDir) | Out-Null
    Move-Item -LiteralPath $source -Destination $InstallDir
    Set-Content -LiteralPath $marker -Value $Version -Encoding ASCII
    Ensure-Launcher

    Write-Host "clinic-wa $Version installed in $InstallDir"
    Write-Host "Launcher: $(Join-Path $BinDir 'clinic-wa.cmd')"
}
finally {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
}
