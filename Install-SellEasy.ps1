[CmdletBinding()]
param(
    [string]$DarktableDirectory,
    [string]$ImageMagickPath,
    [string]$ExifToolPath,
    [string]$PythonPath,
    [string]$UvPath,
    [string]$GitPath,
    [string]$ToolSearchRoot, # optional common directory for portable installations
    [string]$DownloadDirectory, # compatibility with the previous installer
    [switch]$Repair,
    [switch]$SkipBackgroundRemoval
)
$ErrorActionPreference = 'Stop'
if ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'SellEasy requires Windows x64.'
}
$root = $PSScriptRoot
$tools = Join-Path $root 'components/tools'
$local = Join-Path $root '.selleasy'
$deps = Join-Path $root 'dependencies'
$manifest = Join-Path $deps 'tools.json'
$lock = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
. (Join-Path $root 'components/scripts/Resolve-PhotoTools.ps1')
foreach ($dir in @($tools, $local, (Join-Path $root 'data/input'), (Join-Path $root 'data/output'), (Join-Path $root 'data/previews'))) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}
if ($DownloadDirectory) { Write-Warning 'DownloadDirectory is obsolete. WinGet and uv manage their own downloads.' }
Update-SellEasyProcessPath

function Invoke-CheckedNative {
    param([string]$Executable, [string[]]$Arguments, [string]$Operation)
    $saved = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $Executable @Arguments | Out-Host
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $saved }
    if ($code -ne 0) { throw "$Operation failed (exit $code)." }
}

$overrides = @{
    git=$GitPath; uv=$UvPath; python_runtime=$PythonPath;
    darktable=$DarktableDirectory; imagemagick=$ImageMagickPath; exiftool=$ExifToolPath
}
$config = [ordered]@{}
# Reuse saved custom locations on subsequent runs, but never trust a stale version.
$configFile = Join-Path $local 'tools.json'
$previous = $null
if (Test-Path -LiteralPath $configFile -PathType Leaf) {
    try { $previous = Get-Content -LiteralPath $configFile -Raw | ConvertFrom-Json } catch { Write-Warning 'Ignoring an invalid local tool configuration.' }
}
foreach ($name in @('python_runtime','uv','git','darktable','imagemagick','exiftool')) {
    $spec = $lock.$name
    $savedPath = if ($previous) { [string]$previous.$name } else { '' }
    Write-Host "Looking for a compatible $name $($spec.version)..."
    $path = Find-SellEasyTool -Name $name -Spec $spec -Root $root -ExplicitPath $overrides[$name] -SavedPath $savedPath -SearchRoot $ToolSearchRoot
    if ($path) { Write-Host "Reusing existing $name : $path" }
    # Bootstrap uv with standard Python/pip, never with WinGet.
    if (-not $path -and $name -eq 'uv') {
        $bootstrap = Join-Path $local 'uv-bootstrap'
        $bootstrapPython = Join-Path $bootstrap 'Scripts/python.exe'
        $bootstrapUv = Join-Path $bootstrap 'Scripts/uv.exe'
        if (-not (Test-SellEasyTool -Path $bootstrapUv -Spec $spec)) {
            Write-Host "Installing uv $($spec.version) with pip..." -ForegroundColor Cyan
            Invoke-CheckedNative $config.python_runtime @('-m','venv',$bootstrap) 'Create uv bootstrap environment'
            Invoke-CheckedNative $bootstrapPython @('-m','pip','install','--disable-pip-version-check','--no-input','--only-binary=:all:','--force-reinstall',("uv==" + $spec.version)) 'Install pinned uv with pip'
        }
        if (-not (Test-SellEasyTool -Path $bootstrapUv -Spec $spec)) {
            throw "pip did not produce the required uv executable: $bootstrapUv"
        }
        $path = (Get-Item -LiteralPath $bootstrapUv).FullName
    }
    if (-not $path) {
        $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $winget) { throw 'WinGet is required for missing system tools. Install/update Microsoft App Installer, then rerun install.cmd.' }
        $version = if ($spec.winget_version) { [string]$spec.winget_version } else { [string]$spec.version }
        $arguments = @('install','--id',[string]$spec.id,'--exact','--source','winget','--architecture','x64','--silent','--accept-package-agreements','--accept-source-agreements','--disable-interactivity')
        if ($version) { $arguments += @('--version',$version) }
        Write-Host "Installing $($spec.id) $version with WinGet..." -ForegroundColor Cyan
        $saved = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & $winget.Source @arguments | Out-Host
            $wingetExit = $LASTEXITCODE
        } finally { $ErrorActionPreference = $saved }
        Update-SellEasyProcessPath
        $path = Find-SellEasyTool -Name $name -Spec $spec -Root $root -SavedPath $savedPath -SearchRoot $ToolSearchRoot
        if (-not $path) {
            $hexExit = '0x{0:X8}' -f ([int]$wingetExit)
            if ($wingetExit -eq -1978335189) {
                Write-Warning 'WinGet found no applicable update. This does not verify the installed executable.'
            }
            throw "WinGet exit $wingetExit ($hexExit); no verified $($spec.exe) $($spec.version) found. Run install.cmd -Verbose to see rejected candidates, or pass its custom path / -ToolSearchRoot. See README.md."
        }
        if ($wingetExit -ne 0) { Write-Warning "WinGet returned $wingetExit, but a compatible executable was verified." }
    }
    $config[$name] = $path
    Write-Host "Verified $name : $path" -ForegroundColor Green
}
$configObject = [pscustomobject]$config
Set-SellEasyToolEnvironment -Root $root -Config $configObject
$git = $config.git
$uv = $config.uv
$pythonHome = $config.python_runtime
$venv = Join-Path $tools 'photo-xmp'
$python = Join-Path $venv 'Scripts/python.exe'
$runtime = Join-Path $deps 'runtime.txt'
$constraints = Join-Path $deps 'build.txt'
$patch = Join-Path $tools 'photo-xmp-windows.patch'
$stamp = Join-Path $venv '.selleasy-lock'
$currentLock = ('winget-v1', (Get-FileHash -LiteralPath $manifest).Hash, (Get-FileHash -LiteralPath $patch).Hash, (Get-FileHash -LiteralPath $runtime).Hash, (Get-FileHash -LiteralPath $constraints).Hash, $pythonHome) -join ':'

function Test-ExistingVenv {
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { return $false }
    $saved = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $result = @'
import os, sys
assert sys.version_info[:2] == (3, 14)
assert sys.prefix != sys.base_prefix
print(os.path.normcase(os.path.realpath(sys._base_executable)))
'@ | & $python -I - 2>$null
        if ($LASTEXITCODE -ne 0) { return $false }
        $base = [string]($result | Select-Object -Last 1)
        $expected = & $pythonHome -I -c 'import os,sys; print(os.path.normcase(os.path.realpath(sys.executable)))' 2>$null
        return ($LASTEXITCODE -eq 0 -and $base.Trim() -ieq ([string]$expected).Trim())
    } catch { return $false } finally { $ErrorActionPreference = $saved }
}

function Test-InstalledPhotoXmp {
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { return $false }
    $saved = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        @'
import inspect, json, sys
from pathlib import Path
from importlib.metadata import version
from photo_xmp import cli
root = Path(sys.argv[1])
expected = dict(line.split('==', 1) for line in (root/'dependencies/runtime.txt').read_text(encoding='utf-8-sig').splitlines() if line.strip() and not line.startswith('#'))
expected['photo-xmp'] = json.loads((root/'dependencies/tools.json').read_text(encoding='utf-8-sig'))['photo_xmp']['version']
assert all(version(k) == v for k, v in expected.items()), expected
assert 'temporary.as_posix()' in inspect.getsource(cli.render), 'Windows output path patch missing'
assert Path(cli.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), cli.__file__
'@ | & $python -I - $root 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) { return $false }
        & $uv pip check --python $python 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false } finally { $ErrorActionPreference = $saved }
}

$venvOK = Test-ExistingVenv
$reuse = (-not $Repair -and $venvOK -and (Test-Path -LiteralPath $stamp -PathType Leaf) -and
    ((Get-Content -LiteralPath $stamp -Raw).Trim() -eq $currentLock) -and (Test-InstalledPhotoXmp))
if (-not $reuse) {
    # A real, isolated Git checkout prevents git apply from silently skipping paths
    # inside the parent SellEasy worktree. No downloaded source ZIP is needed.
    $source = Join-Path $local ('photo-xmp-build-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $source | Out-Null
    $backup = $null
    $success = $false
    try {
        Invoke-CheckedNative $git @('-C',$source,'init','--quiet') 'Git init'
        # Do not inherit the user's Git line-ending conversion for this checkout.
        Invoke-CheckedNative $git @('-C',$source,'config','--local','core.autocrlf','false') 'Configure source line endings'
        Invoke-CheckedNative $git @('-C',$source,'config','--local','core.eol','lf') 'Configure source LF'
        Invoke-CheckedNative $git @('-C',$source,'fetch','--depth=1',[string]$lock.photo_xmp.git,[string]$lock.photo_xmp.revision) 'Fetch pinned photo-xmp'
        Invoke-CheckedNative $git @('-C',$source,'checkout','--detach','FETCH_HEAD') 'Checkout photo-xmp'
        $head = (& $git -C $source rev-parse HEAD | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $head -ne $lock.photo_xmp.revision) { throw 'Unexpected photo-xmp revision.' }
        # A patch checked out by Git for Windows can contain CRLF. Normalize
        # a private copy to LF and UTF-8 without BOM before git apply.
        # Keep the original patch (and the user's Git settings) unchanged.
        $normalizedPatch = Join-Path $source '.git/selleasy-windows.patch'
        $patchText = [System.IO.File]::ReadAllText($patch)
        $patchText = $patchText.Replace("`r`n", "`n").Replace("`r", "`n")
        if (-not $patchText.EndsWith("`n")) { $patchText += "`n" }
        [System.IO.File]::WriteAllText($normalizedPatch, $patchText, [System.Text.UTF8Encoding]::new($false))
        Write-Host 'Applying Windows path patch (normalized LF, isolated Git checkout)...'
        Invoke-CheckedNative $git @('-C',$source,'apply','--index','--check',$normalizedPatch) 'Check Windows patch'
        Invoke-CheckedNative $git @('-C',$source,'apply','--index',$normalizedPatch) 'Apply Windows patch'
        Invoke-CheckedNative $git @('-C',$source,'apply','--index','--reverse','--check',$normalizedPatch) 'Verify Windows patch'
        $cli = Get-Content -LiteralPath (Join-Path $source 'src/photo_xmp/cli.py') -Raw
        if (-not $cli.Contains('temporary.as_posix()')) { throw 'Windows path patch not present in the checkout.' }
        if (-not $venvOK) {
            if (Test-Path -LiteralPath $venv) {
                $backup = Join-Path $tools ('.previous-photo-xmp-' + [guid]::NewGuid().ToString('N'))
                Move-Item -LiteralPath $venv -Destination $backup
                Write-Host "Previous environment backed up to $backup"
            }
            Invoke-CheckedNative $uv @('venv','--python',$pythonHome,$venv) 'Create Python environment'
        }
        if (Test-Path -LiteralPath $stamp) { Remove-Item -LiteralPath $stamp -Force }
        Push-Location -LiteralPath $root
        try {
            # Relative constraint paths retain compatibility with the pinned build backend.
            Invoke-CheckedNative $uv @('pip','install','--link-mode','copy','--python',$python,'--build-constraints','./dependencies/build.txt','--requirement','./dependencies/runtime.txt','--reinstall-package','photo-xmp',$source) 'Install photo-xmp'
        } finally { Pop-Location }
        if (-not (Test-InstalledPhotoXmp)) { throw 'Installed photo-xmp failed version, patch or dependency verification.' }
        Set-Content -LiteralPath $stamp -Value $currentLock -Encoding UTF8
        $success = $true
    } catch {
        if ($backup -and (Test-Path -LiteralPath $backup)) {
            if (Test-Path -LiteralPath $venv) {
                $failed = Join-Path $tools ('.failed-photo-xmp-' + [guid]::NewGuid().ToString('N'))
                Move-Item -LiteralPath $venv -Destination $failed
            }
            Move-Item -LiteralPath $backup -Destination $venv
        }
        Write-Warning "Build files retained for diagnosis: $source"
        throw
    } finally {
        if ($success) { Remove-Item -LiteralPath $source -Recurse -Force -ErrorAction SilentlyContinue }
    }
} else { Write-Host 'Reusing verified photo-xmp environment.' }
# Write local paths only after successful provisioning and package verification.
$tmp = "$configFile.$([guid]::NewGuid().ToString('N')).tmp"
$configObject | ConvertTo-Json | Set-Content -LiteralPath $tmp -Encoding UTF8
Move-Item -LiteralPath $tmp -Destination $configFile -Force

# Skill renames are part of the source update; installation only verifies them.
# Use the actual verified system Python/Git; no PATH assumptions.
Invoke-CheckedNative $pythonHome @('-X','utf8','-I',(Join-Path $root 'components/scripts/check_skills.py'),'--git',$git) 'Verify SellEasy skill namespace'

# Background removal is intentionally isolated from the working photo-xmp venv.
if ($SkipBackgroundRemoval) {
    Write-Warning 'Background removal installation explicitly skipped.'
} else {
    $bgVenv = Join-Path $local 'rembg'
    $bgPython = Join-Path $bgVenv 'Scripts/python.exe'
    $bgScript = Join-Path $root 'components/scripts/background_removal.py'
    $bgRequirements = Join-Path $deps 'background.txt'
    function Test-BackgroundVenv {
        if (-not (Test-Path -LiteralPath $bgPython -PathType Leaf)) { return $false }
        $saved = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $actual = & $bgPython -I -c 'import os,sys; assert sys.prefix != sys.base_prefix; assert sys.version_info[:2] == (3,14); print(os.path.normcase(os.path.realpath(sys._base_executable)))' 2>$null
            if ($LASTEXITCODE -ne 0) { return $false }
            $expected = & $pythonHome -I -c 'import os,sys; print(os.path.normcase(os.path.realpath(sys.executable)))' 2>$null
            return ($LASTEXITCODE -eq 0 -and ([string]$actual).Trim() -ieq ([string]$expected).Trim())
        } catch { return $false } finally { $ErrorActionPreference = $saved }
    }
    function Test-BackgroundRuntime {
        $saved = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & $bgPython -X utf8 -I $bgScript check 2>$null | Out-Null
            if ($LASTEXITCODE -ne 0) { return $false }
            & $uv pip check --python $bgPython 2>$null | Out-Null
            return ($LASTEXITCODE -eq 0)
        } catch { return $false } finally { $ErrorActionPreference = $saved }
    }
    $bgBackup = $null
    try {
        if (-not (Test-BackgroundVenv)) {
            if (Test-Path -LiteralPath $bgVenv) {
                $bgBackup = Join-Path $local ('.previous-rembg-' + [guid]::NewGuid().ToString('N'))
                Move-Item -LiteralPath $bgVenv -Destination $bgBackup
                Write-Host "Previous background environment backed up to $bgBackup"
            }
            Invoke-CheckedNative $uv @('venv','--python',$pythonHome,$bgVenv) 'Create separate background environment'
        }
        if ($Repair -or -not (Test-BackgroundRuntime)) {
            $bgArgs = @('pip','install','--only-binary=:all:','--link-mode','copy','--python',$bgPython,'--requirement',$bgRequirements)
            if ($Repair) { $bgArgs += '--reinstall' }
            Invoke-CheckedNative $uv $bgArgs 'Install rembg CPU and ONNX Runtime'
        } else { Write-Host 'Reusing verified rembg environment.' }
        Invoke-CheckedNative $uv @('pip','check','--python',$bgPython) 'Check background dependencies'
        Invoke-CheckedNative $bgPython @('-X','utf8','-I',$bgScript,'prepare') 'Verify background runtime and prepare BiRefNet weights'
    } catch {
        if ($bgBackup -and (Test-Path -LiteralPath $bgBackup)) {
            if (Test-Path -LiteralPath $bgVenv) {
                Move-Item -LiteralPath $bgVenv -Destination (Join-Path $local ('.failed-rembg-' + [guid]::NewGuid().ToString('N')))
            }
            Move-Item -LiteralPath $bgBackup -Destination $bgVenv
        }
        Write-Warning 'Background setup failed; the verified native tools and photo-xmp environment are retained. Rerun install.cmd after resolving the error. Use -SkipBackgroundRemoval only for explicitly partial installation.'
        throw
    }
}

Write-Host "Setup complete. Tool paths: $configFile. Run doctor.cmd." -ForegroundColor Green
if ($SkipBackgroundRemoval) { Write-Warning 'Partial setup: background removal was skipped.' }
