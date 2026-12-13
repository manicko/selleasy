# Load Selleasy's photo tools for the current PowerShell process.
$componentsDir = Split-Path -Parent $PSScriptRoot
$toolsDir = Join-Path $componentsDir 'tools'
$toolDirectories = @(
    (Join-Path $toolsDir 'photo-xmp\Scripts')
    (Join-Path $toolsDir 'darktable\bin')
    (Join-Path $toolsDir 'imagemagick')
    (Join-Path $toolsDir 'exiftool')
    (Join-Path $toolsDir 'uv')
)

$pathEntries = $env:Path -split ';' | Where-Object { $_ -and $_ -notin $toolDirectories }
$env:Path = ($toolDirectories + @($pathEntries)) -join ';'
$env:PHOTO_XMP_SKILL_DIR = Join-Path (Split-Path -Parent $componentsDir) '.agents\skills\photo-xmp-editing'
$env:FONTCONFIG_FILE = Join-Path $toolsDir 'fontconfig\fonts.conf'
$env:UV_CACHE_DIR = Join-Path $toolsDir 'uv-cache'
$managedPython = Join-Path (Split-Path -Parent $componentsDir) '.selleasy\python'
if (Test-Path -LiteralPath $managedPython -PathType Container) { $env:UV_PYTHON_INSTALL_DIR = $managedPython }
$env:PYTHONUTF8 = '1'
