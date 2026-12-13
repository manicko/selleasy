[CmdletBinding()]
param(
    [switch]$SkipExifTool,
    [switch]$SkipBackgroundRemoval,
    [string]$OpenCodePath,
    [string]$CodexPath
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
& (Join-Path $root 'components/scripts/Use-PhotoTools.ps1') -SkipExifTool:$SkipExifTool
. (Join-Path $root 'components/scripts/Resolve-PhotoTools.ps1')
$config = Get-Content -LiteralPath (Join-Path $root '.selleasy/tools.json') -Raw | ConvertFrom-Json
$tools = Join-Path $root 'components/tools'
$lock = Get-Content -LiteralPath (Join-Path $root 'dependencies/tools.json') -Raw | ConvertFrom-Json

function Get-ClientDiscovery {
    param([string]$Name, [string]$ExplicitPath)

    $names = @("$Name.exe", "$Name.cmd", "$Name.bat")
    $candidates = New-Object 'System.Collections.Generic.List[string]'
    $desktop = New-Object 'System.Collections.Generic.List[string]'
    $directories = New-Object 'System.Collections.Generic.List[string]'

    # The explicit override takes precedence, but is never persisted.
    if ($ExplicitPath) {
        $explicit = [Environment]::ExpandEnvironmentVariables($ExplicitPath.Trim('"'))
        if (Test-Path -LiteralPath $explicit -PathType Container) {
            foreach ($fileName in $names) { $candidates.Add((Join-Path $explicit $fileName)) }
        } elseif (Test-Path -LiteralPath $explicit -PathType Leaf) {
            if ([IO.Path]::GetExtension($explicit) -notin @('.exe','.cmd','.bat')) {
                Write-Warning "Unsupported explicit client file: $explicit"
            } else {
                $candidates.Add((Get-Item -LiteralPath $explicit).FullName)
            }
        } else { Write-Warning "Explicit $Name path does not exist: $explicit" }
    }

    # Also look for portable clients already present in the project or profile.
    $clientRoots = @((Join-Path $tools $Name), (Join-Path $root ".selleasy/$Name"))
    if ($env:USERPROFILE) {
        foreach ($part in @("Tools/$Name", "Apps/$Name", "Programs/$Name")) {
            $clientRoots += (Join-Path $env:USERPROFILE $part)
        }
    }
    foreach ($location in $clientRoots) {
        foreach ($fileName in $names) {
            foreach ($file in @(Get-SellEasyCandidatePaths -Location $location -Exe $fileName -SearchChildren)) { $candidates.Add($file) }
        }
    }

    # Application discovery ignores aliases/functions and unsigned PS shims.
    foreach ($fileName in $names) {
        foreach ($command in @(Get-Command $fileName -CommandType Application -All -ErrorAction SilentlyContinue)) {
            $candidates.Add($command.Source)
        }
    }

    # A shell started before installation may have a stale environment.
    foreach ($scope in @('Process','User','Machine')) {
        $pathValue = [Environment]::GetEnvironmentVariable('Path', $scope)
        foreach ($entry in ($pathValue -split ';')) {
            if ($entry) {
                $expanded = [Environment]::ExpandEnvironmentVariables($entry.Trim().Trim('"'))
                if ($expanded -and [IO.Path]::IsPathRooted($expanded)) { $directories.Add($expanded) }
            }
        }
    }

    # Common native, npm, Scoop, Chocolatey, Bun, pnpm and WinGet locations.
    $locations = @(
        @($env:APPDATA, 'npm'),
        @($env:LOCALAPPDATA, 'pnpm'),
        @($env:LOCALAPPDATA, 'Microsoft/WinGet/Links'),
        @($env:ProgramFiles, 'WinGet/Links'),
        @($env:LOCALAPPDATA, 'Microsoft/WindowsApps'),
        @($env:USERPROFILE, 'scoop/shims'),
        @($env:USERPROFILE, "scoop/apps/$Name/current"),
        @($env:USERPROFILE, '.bun/bin'),
        @($env:USERPROFILE, '.local/bin'),
        @($env:USERPROFILE, ".$Name/bin"),
        @($env:USERPROFILE, "bin/$Name"),
        @($env:USERPROFILE, 'bin'),
        @($env:USERPROFILE, 'Downloads'),
        @($env:USERPROFILE, "Downloads/$Name"),
        @($env:LOCALAPPDATA, "Programs/$Name"),
        @($env:LOCALAPPDATA, "Programs/$Name/bin"),
        @($env:LOCALAPPDATA, "$Name/bin"),
        @($env:ProgramFiles, "$Name/bin"),
        @(${env:ProgramFiles(x86)}, "$Name/bin"),
        @($env:ProgramData, 'chocolatey/bin')
    )
    foreach ($location in $locations) {
        if ($location[0]) { $directories.Add((Join-Path $location[0] $location[1])) }
    }
    foreach ($dir in @($env:NPM_CONFIG_PREFIX, $env:PNPM_HOME)) {
        if ($dir) { $directories.Add([Environment]::ExpandEnvironmentVariables($dir)) }
    }
    if ($env:SCOOP) { $directories.Add((Join-Path $env:SCOOP 'shims')) }
    if ($env:ChocolateyInstall) { $directories.Add((Join-Path $env:ChocolateyInstall 'bin')) }

    # Inspect only matching WinGet package folders, not the entire disk.
    foreach ($base in @($env:LOCALAPPDATA, $env:ProgramFiles)) {
        if (-not $base) { continue }
        $packages = if ($base -eq $env:ProgramFiles) { Join-Path $base 'WinGet/Packages' } else { Join-Path $base 'Microsoft/WinGet/Packages' }
        if (Test-Path -LiteralPath $packages -PathType Container) {
            foreach ($package in @(Get-ChildItem -LiteralPath $packages -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match [regex]::Escape($Name) })) {
                $directories.Add($package.FullName)
                foreach ($child in @(Get-ChildItem -LiteralPath $package.FullName -Directory -ErrorAction SilentlyContinue)) {
                    $directories.Add($child.FullName)
                }
                foreach ($fileName in $names) {
                    foreach ($file in @(Get-ChildItem -LiteralPath $package.FullName -Recurse -File -Filter $fileName -ErrorAction SilentlyContinue)) { $candidates.Add($file.FullName) }
                }
            }
        }
    }

    foreach ($directory in @($directories | Select-Object -Unique)) {
        foreach ($fileName in $names) {
            try { $candidates.Add([IO.Path]::Combine($directory, $fileName)) } catch { }
        }
    }

    # App Paths can point to GUI executables. Treat these as installation
    # evidence, not proof of an operational command-line client.
    foreach ($hive in @('HKCU:', 'HKLM:')) {
        foreach ($branch in @('Software/Microsoft/Windows/CurrentVersion', 'Software/WOW6432Node/Microsoft/Windows/CurrentVersion')) {
            $appPaths = "$hive/$branch/App Paths"
            foreach ($exe in @("$Name.exe", "$Name-desktop.exe")) {
                $key = Get-Item -LiteralPath (Join-Path $appPaths $exe) -ErrorAction SilentlyContinue
                if ($key) {
                    $file = [Environment]::ExpandEnvironmentVariables(([string]$key.GetValue('')).Trim('"'))
                    if ($file -and (Test-Path -LiteralPath $file -PathType Leaf)) { $desktop.Add($file) }
                }
            }
            $uninstall = "$hive/$branch/Uninstall"
            foreach ($key in @(Get-ChildItem -LiteralPath $uninstall -ErrorAction SilentlyContinue)) {
                $item = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
                if ($item.DisplayName -and $item.DisplayName -match "(?i)\b$([regex]::Escape($Name))\b") {
                    $desktop.Add(("{0} {1} {2}" -f $item.DisplayName, $item.DisplayVersion, $item.InstallLocation).Trim())
                    $registeredLocations = @([string]$item.InstallLocation)
                    foreach ($raw in @($item.DisplayIcon, $item.UninstallString)) {
                        $registeredLocations += @(Get-SellEasyRegisteredExecutable -Value $raw)
                    }
                    foreach ($location in $registeredLocations) {
                        foreach ($fileName in $names) {
                            foreach ($file in @(Get-SellEasyCandidatePaths -Location $location -Exe $fileName)) { $candidates.Add($file) }
                        }
                    }
                }
            }
        }
    }
    foreach ($base in @($env:LOCALAPPDATA, $env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if (-not $base) { continue }
        foreach ($relative in @("Programs/$Name/$Name-desktop.exe", "Programs/$Name/$Name.exe", "$Name/$Name-desktop.exe", "$Name/$Name.exe", "Programs/$Name Desktop/$Name.exe")) {
            $file = Join-Path $base $relative
            if (Test-Path -LiteralPath $file -PathType Leaf) { $desktop.Add($file) }
        }
    }

    # Start menu registrations also cover some desktop-only installations.
    if (Get-Command Get-StartApps -ErrorAction SilentlyContinue) {
        try {
            foreach ($app in @(Get-StartApps -ErrorAction Stop | Where-Object { $_.Name -match "(?i)\b$([regex]::Escape($Name))\b" })) {
                $desktop.Add(("Start menu: {0} ({1})" -f $app.Name, $app.AppID))
            }
        } catch { }
    }

    $found = @($candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf -ErrorAction SilentlyContinue) } | Select-Object -Unique)
    $onPath = @(foreach ($fileName in $names) { Get-Command $fileName -CommandType Application -ErrorAction SilentlyContinue })
    [pscustomobject]@{
        Name = $Name
        OnPath = @($onPath | ForEach-Object { $_.Source })
        Candidates = $found
        InstallationEvidence = @($desktop | Select-Object -Unique)
    }
}

function Write-ClientStatus {
    param([string]$Name, [string]$ExplicitPath)
    $result = Get-ClientDiscovery -Name $Name -ExplicitPath $ExplicitPath
    if ($result.OnPath.Count -gt 0) {
        Write-Host "Client executable on PATH: $Name" -ForegroundColor Green
        $result.OnPath | ForEach-Object { Write-Host "  $_" }
    } elseif ($result.Candidates.Count -gt 0) {
        Write-Host "Client executable found outside current PATH: $Name" -ForegroundColor Yellow
        $result.Candidates | ForEach-Object { Write-Host "  $_" }
        Write-Host '  Use its full path or add its parent directory to PATH.'
    } elseif ($result.InstallationEvidence.Count -gt 0) {
        Write-Host "Client installation detected: $Name (CLI not resolved)" -ForegroundColor Yellow
    } else {
        Write-Host "Optional client not discovered: $Name (not proof of absence)."
        Write-Host "  Supply -${Name}Path with the full path if installed elsewhere."
    }
    foreach ($entry in $result.InstallationEvidence) { Write-Host "  Installation evidence: $entry" }
    if ($result.Candidates.Count -gt 0) { Write-Host '  Executable discovery only; version and authentication are not tested.' }
}

Write-Host 'Checking resolved native tools...'
foreach ($name in @('git','uv','python_runtime','darktable','imagemagick','exiftool')) {
    if ($SkipExifTool -and $name -eq 'exiftool') {
        Write-Warning 'ExifTool execution and metadata read skipped.'
        continue
    }
    $path = [string]$config.$name
    $spec = $lock.$name
    if (-not (Test-SellEasyTool -Path $path -Spec $spec)) { throw "Could not verify $name at $path. Rerun install.cmd." }
    Write-Host "Verified $name : $path"
}
$python = Join-Path $tools 'photo-xmp/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Missing project Python environment. Run install.cmd.' }
@'
import json
import sys
from importlib.metadata import version
from pathlib import Path
deps = Path(sys.argv[1]) / 'dependencies'
expected = dict(line.split('==', 1) for line in (deps / 'runtime.txt').read_text(encoding='utf-8-sig').splitlines() if line.strip() and not line.startswith('#'))
expected['photo-xmp'] = json.loads((deps / 'tools.json').read_text(encoding='utf-8-sig'))['photo_xmp']['version']
actual = {package: version(package) for package in expected}
if actual != expected:
    raise SystemExit(f'Expected {expected}; installed {actual}')
print(actual)
'@ | & $python -I - $root
if ($LASTEXITCODE) { throw 'Python dependency verification failed.' }
& ([string]$config.uv) pip check --python $python
if ($LASTEXITCODE) { throw 'Python dependency consistency check failed.' }

# Check the actual imported module, not only its version or install stamp.
$patchStatus = @'
import inspect
from photo_xmp import cli
from pathlib import Path
import sys
print(int("temporary.as_posix()" in inspect.getsource(cli.render) and Path(cli.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())))
'@ | & $python -I -
if ($LASTEXITCODE) { throw 'Could not inspect the installed photo-xmp renderer.' }
$patchPresent = ([string]($patchStatus | Select-Object -Last 1)).Trim() -eq '1'
if (-not $patchPresent) {
    throw 'Installed photo-xmp is missing the verified Windows output-path patch. Run install.cmd -Repair.'
}

& $python -X utf8 -I (Join-Path $root 'components/scripts/check_skills.py') --git ([string]$config.git)
if ($LASTEXITCODE) { throw 'Skill namespace or cross-reference check failed. Apply the source update.' }
foreach ($skill in @('se-photo-edit','se-product-identify','se-listing-write','se-price-research','se-listing-prepare','se-photo-xmp-editing','se-image-manipulation-image-magick','se-background-remove')) {
    $file = Join-Path $root ".agents/skills/$skill/SKILL.md"
    if (-not (Select-String -LiteralPath $file -Pattern "^name: $skill\s*$" -Quiet)) { throw "Missing skill $skill." }
}
foreach ($role in @('visual-market','independent-verifier','complex-review')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root ".codex/agents/$role.toml"))) { throw "Missing role $role." }
    if (-not (Test-Path -LiteralPath (Join-Path $root ".opencode/agents/$role.md"))) { throw "Missing OpenCode role $role." }
}
foreach ($file in @('AGENTS.md', '.codex/config.toml', 'PHOTO_EDITING.md', 'LISTING_PREPARATION.md', 'BACKGROUND_REMOVAL.md')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $file) -PathType Leaf)) { throw "Missing workflow file $file." }
}
foreach ($client in @(@{Name='codex'; Path=$CodexPath}, @{Name='opencode'; Path=$OpenCodePath})) {
    try { Write-ClientStatus -Name $client.Name -ExplicitPath $client.Path }
    catch { Write-Warning "Optional client discovery failed for $($client.Name): $_" }
}
& $python (Join-Path $root 'tests/selection_smoke.py')
if ($LASTEXITCODE) { throw 'Duplicate detection or scoring smoke test failed.' }

$smoke = Join-Path ([IO.Path]::GetTempPath()) ('selleasy-smoke-' + [guid]::NewGuid())
New-Item -ItemType Directory $smoke | Out-Null
Write-Host "Smoke test directory: $smoke"
$source = Join-Path $smoke 'source.jpg'
$xmp = Join-Path $smoke 'exposure.xmp'
$render = Join-Path $smoke 'render.tif'
$renderLog = Join-Path $smoke 'darktable-render.log'
$export = Join-Path $smoke 'export.jpg'
$profilePath = Join-Path $env:WINDIR 'System32/spool/drivers/color/sRGB Color Space Profile.icm'
$magickExe = [string]$config.imagemagick
$darktableCli = [string]$config.darktable
$photoXmp = Join-Path $tools 'photo-xmp/Scripts/photo-xmp.exe'
& $magickExe -size 320x240 'gradient:#455061-#c5b8a1' -type TrueColor $source
if ($LASTEXITCODE) { throw 'Synthetic fixture failed.' }
$hash = (Get-FileHash -LiteralPath $source).Hash
& $photoXmp edit exposure --source $source --exposure 0.20 --output $xmp
if ($LASTEXITCODE) { throw 'XMP authoring failed.' }
& $photoXmp validate $xmp
if ($LASTEXITCODE) { throw 'XMP validation failed.' }

# Always retain darktable stdout/stderr. Do not treat exit code 0 alone as success.
& $photoXmp render --source $source --xmp $xmp --output $render --fresh-config --log $renderLog --darktable-cli $darktableCli
$renderExit = $LASTEXITCODE
if ($renderExit -ne 0 -or -not (Test-Path -LiteralPath $render -PathType Leaf) -or (Get-Item -LiteralPath $render).Length -le 0) {
    if (Test-Path -LiteralPath $renderLog -PathType Leaf) {
        Write-Host "darktable log: $renderLog"
        Get-Content -LiteralPath $renderLog -Tail 100 | ForEach-Object { Write-Host $_ }
    } else { Write-Warning 'No darktable log was produced.' }
    if (-not $patchPresent) { Write-Warning 'Repair the installed Windows path patch before interpreting this as a darktable compatibility failure.' }
    throw "Lossless render failed (photo-xmp exit $renderExit). Diagnostic files: $smoke"
}
# Confirm the file is a decodable TIFF with the expected dimensions.
$renderSpec = & $magickExe identify -format '%m|%wx%h' $render
if ($LASTEXITCODE -or $renderSpec -ne 'TIFF|320x240') { throw "Invalid lossless render: $renderSpec. Files: $smoke" }
if (-not (Test-Path -LiteralPath $profilePath -PathType Leaf)) { throw "Missing Windows sRGB profile: $profilePath" }
& $magickExe $render -auto-orient -profile $profilePath -resize '1200x1200>' -background '#eeeeee' -gravity center -extent 1200x1200 -quality 90 $export
if ($LASTEXITCODE) { throw 'JPEG export failed.' }
$spec = & $magickExe identify -format '%m|%wx%h|%[colorspace]|%[profile:icc]|%Q' $export
if ($LASTEXITCODE -or $spec -notmatch '^JPEG\|1200x1200\|sRGB\|sRGB[^|]*\|90$' -or (Get-Item -LiteralPath $export).Length -gt 1000000) {
    throw "Invalid standard export: $spec."
}
$noise = Join-Path $smoke 'texture.png'
$limited = Join-Path $smoke 'size-limited.jpg'
& $magickExe -size 1200x1200 xc: +noise Random -type TrueColor $noise
if ($LASTEXITCODE) { throw 'Compression fixture failed.' }
& $magickExe $noise -profile $profilePath -quality 90 -define jpeg:extent=1000000 $limited
if ($LASTEXITCODE -or (Get-Item -LiteralPath $limited).Length -gt 1000000) { throw 'JPEG compression limit failed.' }
if (-not $SkipExifTool) {
    $meta = & ([string]$config.exiftool) -s3 -ImageWidth -ImageHeight $export
    if ($LASTEXITCODE -or ($meta -join ',') -ne '1200,1200') { throw 'ExifTool metadata check failed.' }
}
if ((Get-FileHash -LiteralPath $source).Hash -ne $hash) { throw 'The synthetic original changed.' }
Write-Host "Passed photo-XMP render, standard JPEG and compression tests. Synthetic files: $smoke" -ForegroundColor Green
$delivery = Join-Path $smoke 'verified-export'
New-Item -ItemType Directory -Path $delivery | Out-Null
Copy-Item -LiteralPath $export -Destination (Join-Path $delivery '001.jpg')
& $python (Join-Path $root 'components/scripts/verify_exports.py') $delivery
if ($LASTEXITCODE) { throw 'Final export verifier failed on the actual smoke JPEG.' }
& $python (Join-Path $root 'tests/test_workflow_tools.py')
if ($LASTEXITCODE) { throw 'Workflow helper regression tests failed.' }
& $python -X utf8 -I (Join-Path $root 'components/scripts/run_tool.py') magick -version
if ($LASTEXITCODE) { throw 'Fresh-process tool dispatcher failed.' }
if ($SkipExifTool) { Write-Warning 'Partial verification: ExifTool was skipped.' }


# Test actual model inference, not just package presence. Existing photo checks
# run first, so an optional component cannot mask an earlier rendering failure.
if ($SkipBackgroundRemoval) {
    Write-Warning 'Partial verification: background removal skipped.'
} else {
    $bgPython = Join-Path $root '.selleasy/rembg/Scripts/python.exe'
    $bgScript = Join-Path $root 'components/scripts/background_removal.py'
    if (-not (Test-Path -LiteralPath $bgPython -PathType Leaf)) { throw 'Missing isolated background environment. Run install.cmd.' }
    & ([string]$config.uv) pip check --python $bgPython
    if ($LASTEXITCODE) { throw 'Background dependency consistency check failed. Run install.cmd.' }
    & $bgPython -X utf8 (Join-Path $root 'tests/test_background_removal.py')
    if ($LASTEXITCODE) { throw 'Background helper regression tests failed.' }
    & $bgPython -X utf8 -I $bgScript smoke
    if ($LASTEXITCODE) { throw 'BiRefNet CPU smoke test failed. See preceding diagnostic output.' }
}
if (-not $SkipBackgroundRemoval -and -not $SkipExifTool) {
    Write-Host 'All SellEasy doctor checks passed.' -ForegroundColor Green
}
