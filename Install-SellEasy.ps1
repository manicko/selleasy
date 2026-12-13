[CmdletBinding()]
param(
    [string]$DownloadDirectory,
    [string]$DarktableDirectory
)

$ErrorActionPreference = 'Stop'

if ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'The locked dependencies target Windows x64. See README.md.'
}

$root = $PSScriptRoot
$deps = Join-Path $root 'dependencies'
$lock = Get-Content -LiteralPath (Join-Path $deps 'tools.json') -Raw | ConvertFrom-Json
$tools = Join-Path $root 'components/tools'
$local = Join-Path $root '.selleasy'

foreach ($directory in @(
    $tools,
    $local,
    (Join-Path $root 'data/input'),
    (Join-Path $root 'data/output'),
    (Join-Path $root 'data/previews')
)) {
    New-Item -ItemType Directory -Force $directory | Out-Null
}

Get-Command git -ErrorAction Stop | Out-Null

if (-not $DownloadDirectory) {
    $DownloadDirectory = Join-Path $local 'downloads'
}

$DownloadDirectory = (
    New-Item -ItemType Directory -Force $DownloadDirectory
).FullName

Write-Host "Download and build directory: $DownloadDirectory"


# ============================================================
# Download and verify dependencies
# ============================================================

function Get-VerifiedArchive($asset) {
    $file = Join-Path $DownloadDirectory $asset.file

    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        $partial = "$file.partial"

        Write-Host "Downloading $($asset.file)..."

        $curl = Get-Command curl.exe `
            -CommandType Application `
            -ErrorAction SilentlyContinue |
            Select-Object -First 1

        if ($curl) {
            & $curl.Source `
                --fail `
                --location `
                --show-error `
                --progress-bar `
                --connect-timeout 30 `
                --speed-limit 1024 `
                --speed-time 90 `
                --retry 2 `
                --output $partial `
                -- $asset.url

            if ($LASTEXITCODE) {
                throw "Download failed for $($asset.file) (curl exit code $LASTEXITCODE). Rerun install.cmd to retry."
            }
        }
        else {
            $savedProgress = $ProgressPreference

            try {
                $ProgressPreference = 'SilentlyContinue'

                Invoke-WebRequest `
                    -UseBasicParsing `
                    -Uri $asset.url `
                    -TimeoutSec 900 `
                    -OutFile $partial
            }
            finally {
                $ProgressPreference = $savedProgress
            }
        }

        if ((Get-FileHash -LiteralPath $partial).Hash -ne $asset.sha256) {
            throw "SHA-256 mismatch for $($asset.file). Inspect the source before retrying."
        }

        Move-Item -LiteralPath $partial -Destination $file
    }
    elseif ((Get-FileHash -LiteralPath $file).Hash -ne $asset.sha256) {
        throw "SHA-256 mismatch for $file."
    }
    else {
        Write-Host "Reusing verified $($asset.file)."
    }

    return $file
}


# ============================================================
# Fast ZIP extraction using .NET
# Compatible with Windows PowerShell 5.1
# ============================================================

function Expand-ZipFast {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Archive,

        [Parameter(Mandatory = $true)]
        [string]$Destination
    )

    Add-Type -AssemblyName System.IO.Compression.FileSystem

    $zip = Get-Item -LiteralPath $Archive
    $target = [System.IO.Path]::GetFullPath($Destination)

    if (Test-Path -LiteralPath $target) {
        throw "ZIP destination already exists: $target"
    }

    Write-Host ''
    Write-Host (
        "Extracting ZIP: {0} ({1:N2} MB)" -f
        $zip.Name,
        ($zip.Length / 1MB)
    ) -ForegroundColor Cyan

    Write-Host "Destination: $target"

    $timer = [System.Diagnostics.Stopwatch]::StartNew()

    try {
        [System.IO.Compression.ZipFile]::ExtractToDirectory(
            $zip.FullName,
            $target
        )

        Write-Host (
            "ZIP extracted in {0:N2} seconds." -f
            $timer.Elapsed.TotalSeconds
        ) -ForegroundColor Green
    }
    catch {
        Write-Warning (
            "ZIP extraction failed after {0:N2} seconds." -f
            $timer.Elapsed.TotalSeconds
        )

        if (Test-Path -LiteralPath $target -PathType Container) {
            try {
                Remove-Item `
                    -LiteralPath $target `
                    -Recurse `
                    -Force `
                    -ErrorAction Stop
            }
            catch {
                Write-Warning "Could not clean temporary directory: $target"
            }
        }

        throw
    }
    finally {
        $timer.Stop()
    }
}


# ============================================================
# Install native tools from verified archives
# ============================================================

function Install-Archive(
    $asset,
    [string]$folder,
    [string]$executable
) {
    $dest = Join-Path $tools $folder

    $hasRuntime = Test-Path `
        -LiteralPath (Join-Path $dest $executable) `
        -PathType Leaf

    $marker = Join-Path $dest '.selleasy-archive'

    if (
        $hasRuntime -and (
            -not (Test-Path -LiteralPath $marker) -or
            (Get-Content -LiteralPath $marker -Raw).Trim() -eq $asset.sha256
        )
    ) {
        return
    }

    if ((Test-Path -LiteralPath $dest) -and -not $hasRuntime) {
        throw "Inspect the existing incomplete directory $dest."
    }

    $archive = Get-VerifiedArchive $asset

    $staging = Join-Path $tools (
        '.staging-' + $folder + '-' + [guid]::NewGuid()
    )

    $backup = $null

    try {
        # Extract 7z archives using the verified standalone 7-Zip.

        if ($archive.EndsWith(
            '.7z',
            [StringComparison]::OrdinalIgnoreCase
        )) {
            $extractor = Get-VerifiedArchive $lock.sevenzip

            New-Item -ItemType Directory $staging | Out-Null

            Write-Host "Extracting $($asset.file) with 7-Zip..."

            & $extractor x $archive "-o$staging" -y -bso0 -bsp0

            if ($LASTEXITCODE) {
                throw "7-Zip failed to extract $($asset.file) (exit code $LASTEXITCODE)."
            }
        }

        # Extract ZIP archives directly through .NET.

        elseif ($archive.EndsWith(
            '.zip',
            [StringComparison]::OrdinalIgnoreCase
        )) {
            Expand-ZipFast `
                -Archive $archive `
                -Destination $staging
        }
        else {
            throw "Unsupported archive format: $archive"
        }

        # Validate extracted archive layout.

        if (-not (
            Test-Path `
                -LiteralPath (Join-Path $staging $executable) `
                -PathType Leaf
        )) {
            throw "Unexpected archive layout for $($asset.file)."
        }

        # Store verified archive checksum.

        Set-Content `
            -LiteralPath (Join-Path $staging '.selleasy-archive') `
            -Value $asset.sha256 `
            -Encoding ascii

        # Preserve the previous installation.

        if ($hasRuntime) {
            $backup = Join-Path $tools (
                '.previous-' + $folder + '-' + [guid]::NewGuid()
            )

            Move-Item -LiteralPath $dest -Destination $backup
        }

        # Activate the extracted runtime.

        try {
            Move-Item -LiteralPath $staging -Destination $dest
        }
        catch {
            if ($backup -and -not (Test-Path -LiteralPath $dest)) {
                Move-Item -LiteralPath $backup -Destination $dest
            }

            throw
        }
    }
    finally {
        # Remove incomplete staging directories.

        if (Test-Path -LiteralPath $staging -PathType Container) {
            try {
                Remove-Item `
                    -LiteralPath $staging `
                    -Recurse `
                    -Force `
                    -ErrorAction Stop
            }
            catch {
                Write-Warning "Could not clean temporary directory: $staging"
            }
        }
    }
}


# ============================================================
# Install or reuse uv
# ============================================================

$uv = Get-Command uv `
    -CommandType Application `
    -ErrorAction SilentlyContinue |
    Select-Object -First 1

if (
    $uv -and (
        (& $uv.Source --version | Out-String) -match (
            '^uv ' + [regex]::Escape($lock.uv.version) + '\b'
        )
    )
) {
    $uv = $uv.Source
}
else {
    Install-Archive $lock.uv 'uv' 'uv.exe'

    $uv = Join-Path $tools 'uv/uv.exe'
}


# ============================================================
# Install or reuse Python
# ============================================================

$env:UV_PYTHON_INSTALL_DIR = Join-Path $local 'python'

& (Join-Path $root 'components/scripts/Use-PhotoTools.ps1')

Write-Host 'Checking for Python 3.14...'

$savedErrorActionPreference = $ErrorActionPreference

try {
    # Windows PowerShell may treat redirected native stderr
    # as a terminating error.

    $ErrorActionPreference = 'Continue'

    $pythonHome = & $uv python find `
        --no-project `
        --no-python-downloads `
        3.14 2>$null

    $pythonFindExit = $LASTEXITCODE
}
finally {
    $ErrorActionPreference = $savedErrorActionPreference
}

if ($pythonFindExit -ne 0) {
    Write-Host "Installing Python $($lock.python)..."

    & $uv python install $lock.python

    if ($LASTEXITCODE) {
        throw 'Could not install managed Python.'
    }

    $pythonHome = & $uv python find `
        --no-project `
        --no-python-downloads `
        $lock.python

    if ($LASTEXITCODE) {
        throw 'Could not locate managed Python.'
    }
}


# ============================================================
# Install or reuse darktable
# ============================================================

$darktable = Join-Path $tools 'darktable'
$darktableCli = Join-Path $darktable 'bin/darktable-cli.exe'

if (-not (Test-Path -LiteralPath $darktableCli)) {

    if (Test-Path -LiteralPath $darktable) {
        throw "Inspect the existing incomplete directory $darktable."
    }

    if (-not $DarktableDirectory) {
        foreach ($scope in @('HKCU:', 'HKLM:')) {

            $appPath = "$scope\Software\Microsoft\Windows\CurrentVersion\App Paths\darktable-cli.exe"

            $registered = Get-Item `
                -LiteralPath $appPath `
                -ErrorAction SilentlyContinue

            if ($registered) {
                $exe = $registered.GetValue('')

                if (
                    $exe -and
                    (Test-Path -LiteralPath $exe -PathType Leaf)
                ) {
                    $DarktableDirectory = Split-Path -Parent (
                        Split-Path -Parent $exe
                    )

                    break
                }
            }
        }
    }

    if ($DarktableDirectory) {

        $existingCli = Join-Path `
            $DarktableDirectory `
            'bin/darktable-cli.exe'

        if (
            ((& $existingCli --version | Out-String) -notmatch '\b5\.6\.2\b') -or
            $LASTEXITCODE
        ) {
            throw 'The supplied darktable installation must be version 5.6.2.'
        }

        foreach ($part in @('bin', 'lib', 'share')) {

            if (-not (
                Test-Path `
                    -LiteralPath (Join-Path $DarktableDirectory $part) `
                    -PathType Container
            )) {
                throw "The supplied darktable directory is missing $part."
            }
        }

        New-Item -ItemType Directory $darktable | Out-Null

        Write-Host 'Copying the existing darktable runtime...'

        foreach ($part in @('bin', 'lib', 'share')) {
            Copy-Item `
                -LiteralPath (Join-Path $DarktableDirectory $part) `
                -Destination $darktable `
                -Recurse
        }
    }
    else {
        $installer = Get-VerifiedArchive $lock.darktable

        $installPath = '/DIR="' + $darktable + '"'

        Write-Host 'Installing darktable. The Windows installer may take a few minutes...'

        $process = Start-Process `
            -FilePath $installer `
            -WindowStyle Hidden `
            -ArgumentList @(
                '/VERYSILENT',
                '/SUPPRESSMSGBOXES',
                '/NORESTART',
                '/CURRENTUSER',
                '/NOICONS',
                $installPath
            ) `
            -Wait `
            -PassThru

        if (
            $process.ExitCode -ne 0 -or
            -not (Test-Path -LiteralPath $darktableCli)
        ) {
            throw "darktable installation failed with exit code $($process.ExitCode)."
        }
    }
}


# ============================================================
# Install ImageMagick
# ============================================================

Install-Archive $lock.imagemagick 'imagemagick' 'magick.exe'


# ============================================================
# Install ExifTool
# ZIP extraction now uses .NET instead of Expand-Archive.
# ============================================================

Install-Archive $lock.exiftool 'exiftool' 'ExifTool.exe'


# ============================================================
# Configure photo-xmp
# ============================================================

$venv = Join-Path $tools 'photo-xmp'
$python = Join-Path $venv 'Scripts/python.exe'

$runtime = Join-Path $deps 'runtime.txt'
$constraints = Join-Path $deps 'build.txt'

$patch = Join-Path $tools 'photo-xmp-windows.patch'
$stamp = Join-Path $venv '.selleasy-lock'

$currentLock = (
    $lock.photo_xmp.sha256,
    (Get-FileHash $patch).Hash,
    (Get-FileHash $runtime).Hash,
    (Get-FileHash $constraints).Hash
) -join ':'


# ============================================================
# Reuse an existing compatible Python environment
# ============================================================

if (
    (Test-Path -LiteralPath $python) -and
    (Test-Path -LiteralPath $stamp) -and
    ((Get-Content -LiteralPath $stamp -Raw).Trim() -eq $currentLock)
) {
    & $uv pip check --python $python

    if ($LASTEXITCODE) {
        throw 'Existing Python environment is inconsistent. See README.md for repair.'
    }

    Write-Host 'SellEasy dependencies are already installed. Run doctor.cmd.'

    return
}


# ============================================================
# Download and extract photo-xmp
# ============================================================

$sourceArchive = Get-VerifiedArchive $lock.photo_xmp

Write-Host 'Preparing photo-xmp and its pinned Python dependencies...'

$build = Join-Path $DownloadDirectory (
    'photo-xmp-build-' + [guid]::NewGuid()
)

Expand-ZipFast `
    -Archive $sourceArchive `
    -Destination $build

$source = Join-Path $build (
    'photo-xmp-' + $lock.photo_xmp.revision
)


# ============================================================
# Apply the Windows compatibility patch
# ============================================================

git -C $source apply --check $patch

if ($LASTEXITCODE) {
    throw 'The Windows patch did not match the pinned photo-xmp source.'
}

git -C $source apply $patch

if ($LASTEXITCODE) {
    throw 'The Windows patch could not be applied.'
}


# ============================================================
# Create the Python virtual environment
# ============================================================

if (-not (Test-Path -LiteralPath $python)) {

    & $uv venv --python $pythonHome $venv

    if ($LASTEXITCODE) {
        throw 'Could not create the photo-xmp virtual environment.'
    }
}


# ============================================================
# Install pinned Python dependencies
# ============================================================

Push-Location -LiteralPath $root

try {
    # Keep build constraint paths free of spaces.

    $sourceUri = [uri]::new($source).AbsoluteUri

    & $uv pip install `
        --link-mode copy `
        --python './components/tools/photo-xmp/Scripts/python.exe' `
        --build-constraints './dependencies/build.txt' `
        --requirement './dependencies/runtime.txt' `
        --reinstall-package photo-xmp `
        $sourceUri

    if ($LASTEXITCODE) {
        throw 'Could not install pinned photo-xmp and its dependencies.'
    }
}
finally {
    Pop-Location
}


# ============================================================
# Validate the Python environment
# ============================================================

& $uv pip check --python $python

if ($LASTEXITCODE) {
    throw 'Installed Python dependencies failed validation.'
}

Set-Content `
    -LiteralPath $stamp `
    -Value $currentLock `
    -Encoding ascii

Write-Host ''
Write-Host 'Setup complete. Run doctor.cmd.' -ForegroundColor Green