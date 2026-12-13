[CmdletBinding()]
param([switch]$SkipExifTool)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
& (Join-Path $root 'components/scripts/Use-PhotoTools.ps1')
$tools = Join-Path $root 'components/tools'
$lock = Get-Content -LiteralPath (Join-Path $root 'dependencies/tools.json') -Raw | ConvertFrom-Json
$current = @(
    @{ Path = (Join-Path $tools 'darktable/bin/darktable-cli.exe'); Flag = '--version'; Version = $lock.darktable.version },
    @{ Path = (Join-Path $tools 'imagemagick/magick.exe'); Flag = '-version'; Version = $lock.imagemagick.version }
)
if (-not $SkipExifTool) {
    $current += @{ Path = (Join-Path $tools 'exiftool/ExifTool.exe'); Flag = '-ver'; Version = $lock.exiftool.version }
} else {
    Write-Warning 'ExifTool execution and metadata read skipped. Check both in ordinary PowerShell.'
}
foreach ($item in $current) {
    $version = & $item.Path $item.Flag | Out-String
    if ($LASTEXITCODE -or $version -notmatch [regex]::Escape($item.Version)) {
        throw "Could not verify $($item.Path) at version $($item.Version)."
    }
}
$python = Join-Path $tools 'photo-xmp/Scripts/python.exe'
@'
import json
import sys
from importlib.metadata import version
from pathlib import Path

deps = Path(sys.argv[1]) / 'dependencies'
expected = dict(line.split('==', 1) for line in (deps / 'runtime.txt').read_text().splitlines() if line)
expected['photo-xmp'] = json.loads((deps / 'tools.json').read_text(encoding='utf-8-sig'))['photo_xmp']['version']
actual = {package: version(package) for package in expected}
assert actual == expected, actual
print(actual)
'@ | & $python - $root
if ($LASTEXITCODE) { throw 'Python dependency verification failed.' }
foreach ($skill in @('photo-edit','product-identify','listing-write','price-research','listing-prepare','photo-xmp-editing','image-manipulation-image-magick')) {
    $file = Join-Path $root ".agents/skills/$skill/SKILL.md"
    if (-not (Select-String -LiteralPath $file -Pattern "^name: $skill\s*$" -Quiet)) { throw "Missing skill $skill." }
}
foreach ($role in @('visual-market','independent-verifier','complex-review')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root ".codex/agents/$role.toml"))) { throw "Missing role $role." }
    if (-not (Test-Path -LiteralPath (Join-Path $root ".opencode/agents/$role.md"))) { throw "Missing OpenCode role $role." }
}
foreach ($file in @('AGENTS.md', '.codex/config.toml', 'PHOTO_EDITING.md', 'LISTING_PREPARATION.md')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $file) -PathType Leaf)) { throw "Missing workflow file $file." }
}
foreach ($client in @('codex','opencode')) {
    if (Get-Command $client -ErrorAction SilentlyContinue) { Write-Host "Client found: $client" }
    else { Write-Host "Optional client not on PATH: $client" }
}
& $python (Join-Path $root 'tests/selection_smoke.py')
if ($LASTEXITCODE) { throw 'Duplicate detection or scoring smoke test failed.' }

$smoke = Join-Path ([IO.Path]::GetTempPath()) ('selleasy-smoke-' + [guid]::NewGuid())
New-Item -ItemType Directory $smoke | Out-Null
$source = Join-Path $smoke 'source.jpg'
$xmp = Join-Path $smoke 'exposure.xmp'
$render = Join-Path $smoke 'render.tif'
$export = Join-Path $smoke 'export.jpg'
$profilePath = Join-Path $env:WINDIR 'System32/spool/drivers/color/sRGB Color Space Profile.icm'
magick -size 320x240 'gradient:#455061-#c5b8a1' -type TrueColor $source
if ($LASTEXITCODE) { throw 'Synthetic fixture failed.' }
$hash = (Get-FileHash -LiteralPath $source).Hash
photo-xmp edit exposure --source $source --exposure 0.20 --output $xmp
if ($LASTEXITCODE) { throw 'XMP authoring failed.' }
photo-xmp validate $xmp
if ($LASTEXITCODE) { throw 'XMP validation failed.' }
photo-xmp render --source $source --xmp $xmp --output $render --fresh-config
if ($LASTEXITCODE) { throw 'Lossless render failed.' }

magick $render -auto-orient -profile $profilePath -resize '1200x1200>' -background '#eeeeee' -gravity center -extent 1200x1200 -quality 90 $export
if ($LASTEXITCODE) { throw 'JPEG export failed.' }
$spec = magick identify -format '%m|%wx%h|%[colorspace]|%[profile:icc]|%Q' $export
if ($spec -notmatch '^JPEG\|1200x1200\|sRGB\|sRGB[^|]*\|90$' -or (Get-Item -LiteralPath $export).Length -gt 1000000) {
    throw "Invalid standard export: $spec."
}
$noise = Join-Path $smoke 'texture.png'
$limited = Join-Path $smoke 'size-limited.jpg'
magick -size 1200x1200 xc: +noise Random -type TrueColor $noise
if ($LASTEXITCODE) { throw 'Compression fixture failed.' }
magick $noise -profile $profilePath -quality 90 -define jpeg:extent=1000000 $limited
if ($LASTEXITCODE -or (Get-Item -LiteralPath $limited).Length -gt 1000000) { throw 'JPEG compression limit failed.' }

if (-not $SkipExifTool) {
    $meta = & (Join-Path $tools 'exiftool/ExifTool.exe') -s3 -ImageWidth -ImageHeight $export
    if ($LASTEXITCODE -or ($meta -join ',') -ne '1200,1200') { throw 'ExifTool metadata check failed.' }
}
if ((Get-FileHash -LiteralPath $source).Hash -ne $hash) { throw 'The synthetic original changed.' }
Write-Host "Passed photo-XMP render, standard JPEG and compression tests. Synthetic files: $smoke"
