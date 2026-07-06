param(
    [switch]$NoPause
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root

$OpenRgbUrl = 'https://codeberg.org/OpenRGB/OpenRGB/releases/download/release_candidate_1.0rc3/OpenRGB_1.0rc3_Windows_64_6fbcf62.zip'
$ToolsDir = Join-Path $Root 'tools'
$Dest = Join-Path $ToolsDir 'OpenRGB'
$DownloadDir = Join-Path $ToolsDir 'downloads'
$ZipPath = Join-Path $DownloadDir 'OpenRGB_1.0rc3_Windows_64.zip'
$ExtractDir = Join-Path $ToolsDir 'OpenRGB_extract'
$PathFile = Join-Path $Root 'openrgb_path.txt'

function Write-Step([string]$Text) {
    Write-Host $Text
}

function Write-PathMarker([string]$ExePath) {
    Set-Content -LiteralPath $PathFile -Value $ExePath -Encoding ASCII
}

function Test-ZipReadable([string]$Path) {
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction SilentlyContinue | Out-Null
        $zip = [System.IO.Compression.ZipFile]::OpenRead($Path)
        try {
            return ($zip.Entries.Count -gt 0)
        }
        finally {
            $zip.Dispose()
        }
    }
    catch {
        return $false
    }
}

function Expand-OpenRgbArchive([string]$Zip, [string]$Destination) {
    if (Test-Path -LiteralPath $Destination) {
        Remove-Item -LiteralPath $Destination -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null

    try {
        Expand-Archive -LiteralPath $Zip -DestinationPath $Destination -Force
        return
    }
    catch {
        Write-Step "[WARN] Expand-Archive failed: $($_.Exception.Message)"
        Write-Step "[WARN] Trying tar.exe fallback ..."
    }

    $tar = Get-Command tar.exe -ErrorAction SilentlyContinue
    if (-not $tar) {
        throw 'Expand-Archive failed and tar.exe was not found.'
    }

    & $tar.Source -xf $Zip -C $Destination
    if ($LASTEXITCODE -ne 0) {
        throw "tar.exe failed with exit code $LASTEXITCODE"
    }
}

function Download-Archive([string]$Url, [string]$Target) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $Url -OutFile $Target -UseBasicParsing
    if (-not (Test-Path -LiteralPath $Target)) {
        throw "Downloaded file was not created: $Target"
    }
    $size = (Get-Item -LiteralPath $Target).Length
    if ($size -lt 1000000) {
        throw "Downloaded file is unexpectedly small ($size bytes)."
    }
}

Write-Step '============================================================'
Write-Step ' LogiLightLite - OpenRGB fallback installer'
Write-Step '============================================================'
Write-Step ''
Write-Step 'This installs the portable OpenRGB build into:'
Write-Step "  $Dest"
Write-Step ''
Write-Step 'Source:'
Write-Step "  $OpenRgbUrl"
Write-Step ''

if (Test-Path -LiteralPath (Join-Path $Dest 'OpenRGB.exe')) {
    $exe = (Resolve-Path -LiteralPath (Join-Path $Dest 'OpenRGB.exe')).Path
    Write-Step '[OK] OpenRGB.exe already exists:'
    Write-Step "     $exe"
    Write-PathMarker $exe
    Write-Step "[OK] Path marker written: $PathFile"
    exit 0
}

New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
New-Item -ItemType Directory -Force -Path $DownloadDir | Out-Null

$needDownload = $true
if (Test-Path -LiteralPath $ZipPath) {
    $size = (Get-Item -LiteralPath $ZipPath).Length
    Write-Step "[1/4] Existing archive found: $ZipPath ($size bytes)"
    if ((Test-ZipReadable $ZipPath) -and $size -gt 1000000) {
        Write-Step '[1/4] Reusing existing archive.'
        $needDownload = $false
    }
    else {
        Write-Step '[WARN] Existing archive is not a readable ZIP or is too small. It will be downloaded again.'
        Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue
    }
}

if ($needDownload) {
    Write-Step '[1/4] Downloading OpenRGB portable package ...'
    Download-Archive $OpenRgbUrl $ZipPath
}

Write-Step '[2/4] Extracting OpenRGB archive ...'
try {
    Expand-OpenRgbArchive $ZipPath $ExtractDir
}
catch {
    Write-Step "[WARN] Extraction failed with existing/downloaded archive: $($_.Exception.Message)"
    Write-Step '[WARN] Downloading a fresh copy and trying again ...'
    Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue
    Download-Archive $OpenRgbUrl $ZipPath
    Expand-OpenRgbArchive $ZipPath $ExtractDir
}

Write-Step '[3/4] Locating OpenRGB.exe in extracted files ...'
$exe = Get-ChildItem -LiteralPath $ExtractDir -Recurse -Filter 'OpenRGB.exe' -File | Select-Object -First 1
if (-not $exe) {
    $listing = Get-ChildItem -LiteralPath $ExtractDir -Recurse -File | Select-Object -First 20 | ForEach-Object { $_.FullName }
    throw "OpenRGB.exe was not found in the extracted archive. First extracted files:`n$($listing -join "`n")"
}

Write-Step '[4/4] Installing portable files ...'
$src = $exe.Directory.FullName
if (Test-Path -LiteralPath $Dest) {
    Remove-Item -LiteralPath $Dest -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item -Path (Join-Path $src '*') -Destination $Dest -Recurse -Force

$finalExe = Join-Path $Dest 'OpenRGB.exe'
if (-not (Test-Path -LiteralPath $finalExe)) {
    throw "OpenRGB.exe was not copied to the final destination: $finalExe"
}

$resolvedFinalExe = (Resolve-Path -LiteralPath $finalExe).Path
Write-PathMarker $resolvedFinalExe

Remove-Item -LiteralPath $ExtractDir -Recurse -Force -ErrorAction SilentlyContinue

Write-Step ''
Write-Step '[OK] OpenRGB portable fallback installed:'
Write-Step "     $resolvedFinalExe"
Write-Step '[OK] Path marker written:'
Write-Step "     $PathFile"
Write-Step ''
Write-Step 'You can now start LogiLightLite and use "Apply via OpenRGB".'
exit 0
