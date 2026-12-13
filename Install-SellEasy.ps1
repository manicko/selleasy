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
foreach ($directory in @($tools, $local, (Join-Path $root 'data/input'), (Join-Path $root 'data/output'), (Join-Path $root 'data/previews'))) {
    New-Item -ItemType Directory -Force $directory | Out-Null
}
foreach ($command in @('git', 'tar.exe')) {
    Get-Command $command -ErrorAction Stop | Out-Null
}

if (-not $DownloadDirectory) {
    $DownloadDirectory = Join-Path $local 'downloads'
}
$DownloadDirectory = (New-Item -ItemType Directory -Force $DownloadDirectory).FullName
Write-Host "Download and build directory: $DownloadDirectory"

function Get-VerifiedArchive($asset) {
    $file = Join-Path $DownloadDirectory $asset.file
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        $partial = "$file.partial"
        Invoke-WebRequest -UseBasicParsing -Uri $asset.url -OutFile $partial
        if ((Get-FileHash -LiteralPath $partial).Hash -ne $asset.sha256) {
            throw "SHA-256 mismatch for $($asset.file). Inspect the source before retrying."
        }
        Move-Item -LiteralPath $partial -Destination $file
    }
    if ((Get-FileHash -LiteralPath $file).Hash -ne $asset.sha256) {
        throw "SHA-256 mismatch for $file."
    }
    return $file
}

function Install-Archive($asset, [string]$folder, [string]$executable) {
    $dest = Join-Path $tools $folder
    $hasRuntime = Test-Path -LiteralPath (Join-Path $dest $executable) -PathType Leaf
    $marker = Join-Path $dest '.selleasy-archive'
    if ($hasRuntime -and (-not (Test-Path -LiteralPath $marker) -or
        (Get-Content -LiteralPath $marker -Raw).Trim() -eq $asset.sha256)) { return }
    if ((Test-Path -LiteralPath $dest) -and -not $hasRuntime) { throw "Inspect the existing incomplete directory $dest." }
    $archive = Get-VerifiedArchive $asset
    $staging = Join-Path $tools ('.staging-' + $folder + '-' + [guid]::NewGuid())
    New-Item -ItemType Directory $staging | Out-Null
    tar.exe -xf $archive -C $staging
    if ($LASTEXITCODE -or -not (Test-Path -LiteralPath (Join-Path $staging $executable))) {
        throw "Unexpected archive layout for $($asset.file)."
    }
    Set-Content -LiteralPath (Join-Path $staging '.selleasy-archive') -Value $asset.sha256 -Encoding ascii
    $backup = $null
    if ($hasRuntime) {
        $backup = Join-Path $tools ('.previous-' + $folder + '-' + [guid]::NewGuid())
        Move-Item -LiteralPath $dest -Destination $backup
    }
    try { Move-Item -LiteralPath $staging -Destination $dest }
    catch {
        if ($backup -and -not (Test-Path -LiteralPath $dest)) { Move-Item -LiteralPath $backup -Destination $dest }
        throw
    }
}

$uv = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($uv -and ((& $uv.Source --version | Out-String) -match ('^uv ' + [regex]::Escape($lock.uv.version) + '\b'))) {
    $uv = $uv.Source
} else {
    Install-Archive $lock.uv 'uv' 'uv.exe'
    $uv = Join-Path $tools 'uv/uv.exe'
}
$env:UV_PYTHON_INSTALL_DIR = Join-Path $local 'python'
& (Join-Path $root 'components/scripts/Use-PhotoTools.ps1')
$pythonHome = & $uv python find --no-project --no-python-downloads 3.14 2>$null
if ($LASTEXITCODE -ne 0) {
    & $uv python install $lock.python
    if ($LASTEXITCODE) { throw 'Could not install managed Python.' }
    $pythonHome = & $uv python find --no-project --no-python-downloads $lock.python
    if ($LASTEXITCODE) { throw 'Could not locate managed Python.' }
}

$darktable = Join-Path $tools 'darktable'
$darktableCli = Join-Path $darktable 'bin/darktable-cli.exe'
if (-not (Test-Path -LiteralPath $darktableCli)) {
    if (Test-Path -LiteralPath $darktable) { throw "Inspect the existing incomplete directory $darktable." }
    if (-not $DarktableDirectory) {
        foreach ($scope in @('HKCU:', 'HKLM:')) {
            $appPath = "$scope\Software\Microsoft\Windows\CurrentVersion\App Paths\darktable-cli.exe"
            $registered = Get-Item -LiteralPath $appPath -ErrorAction SilentlyContinue
            if ($registered) {
                $exe = $registered.GetValue('')
                if ($exe -and (Test-Path -LiteralPath $exe -PathType Leaf)) {
                    $DarktableDirectory = Split-Path -Parent (Split-Path -Parent $exe)
                    break
                }
            }
        }
    }
    if ($DarktableDirectory) {
        $existingCli = Join-Path $DarktableDirectory 'bin/darktable-cli.exe'
        if ((& $existingCli --version | Out-String) -notmatch '\b5\.6\.2\b' -or $LASTEXITCODE) {
            throw 'The supplied darktable installation must be version 5.6.2.'
        }
        foreach ($part in @('bin', 'lib', 'share')) {
            if (-not (Test-Path -LiteralPath (Join-Path $DarktableDirectory $part) -PathType Container)) {
                throw "The supplied darktable directory is missing $part."
            }
        }
        New-Item -ItemType Directory $darktable | Out-Null
        foreach ($part in @('bin', 'lib', 'share')) {
            Copy-Item -LiteralPath (Join-Path $DarktableDirectory $part) -Destination $darktable -Recurse
        }
    } else {
        $installer = Get-VerifiedArchive $lock.darktable
        $installPath = '/DIR="' + $darktable + '"'
        $process = Start-Process -FilePath $installer -WindowStyle Hidden -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/CURRENTUSER','/NOICONS',$installPath) -Wait -PassThru
        if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $darktableCli)) {
            throw "darktable installation failed with exit code $($process.ExitCode)."
        }
    }
}

Install-Archive $lock.imagemagick 'imagemagick' 'magick.exe'
Install-Archive $lock.exiftool 'exiftool' 'ExifTool.exe'
$venv = Join-Path $tools 'photo-xmp'
$python = Join-Path $venv 'Scripts/python.exe'
$runtime = Join-Path $deps 'runtime.txt'
$constraints = Join-Path $deps 'build.txt'
$patch = Join-Path $tools 'photo-xmp-windows.patch'
$stamp = Join-Path $venv '.selleasy-lock'
$currentLock = ($lock.photo_xmp.sha256, (Get-FileHash $patch).Hash, (Get-FileHash $runtime).Hash, (Get-FileHash $constraints).Hash) -join ':'
if ((Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $stamp) -and
    ((Get-Content -LiteralPath $stamp -Raw).Trim() -eq $currentLock)) {
    & $uv pip check --python $python
    if ($LASTEXITCODE) { throw 'Existing Python environment is inconsistent. See README.md for repair.' }
    Write-Host 'SellEasy dependencies are already installed. Run doctor.cmd.'
    return
}
$sourceArchive = Get-VerifiedArchive $lock.photo_xmp
$build = Join-Path $DownloadDirectory ('photo-xmp-build-' + [guid]::NewGuid())
Expand-Archive -LiteralPath $sourceArchive -DestinationPath $build
$source = Join-Path $build ('photo-xmp-' + $lock.photo_xmp.revision)
git -C $source apply --check $patch
if ($LASTEXITCODE) { throw 'The Windows patch did not match the pinned photo-xmp source.' }
git -C $source apply $patch
if ($LASTEXITCODE) { throw 'The Windows patch could not be applied.' }

if (-not (Test-Path -LiteralPath $python)) {
    & $uv venv --python $pythonHome $venv
    if ($LASTEXITCODE) { throw 'Could not create the photo-xmp virtual environment.' }
}
Push-Location -LiteralPath $root
try {
    # uv can forward build constraints to a subprocess. Keep those paths free of spaces.
    $sourceUri = [uri]::new($source).AbsoluteUri
    & $uv pip install --link-mode copy --python './components/tools/photo-xmp/Scripts/python.exe' --build-constraints './dependencies/build.txt' --requirement './dependencies/runtime.txt' --reinstall-package photo-xmp $sourceUri
    if ($LASTEXITCODE) { throw 'Could not install pinned photo-xmp and its dependencies.' }
} finally {
    Pop-Location
}
& $uv pip check --python $python
if ($LASTEXITCODE) { throw 'Installed Python dependencies failed validation.' }
Set-Content -LiteralPath $stamp -Value $currentLock -Encoding ascii
Write-Host 'Setup complete. Run doctor.cmd.'
