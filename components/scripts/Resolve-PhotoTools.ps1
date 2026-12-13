# Dot-source this file. Functions do not modify machine/user PATH.
function Update-SellEasyProcessPath {
    $entries = @($env:Path -split ';')
    foreach ($scope in @('Machine','User')) {
        $entries += @([Environment]::GetEnvironmentVariable('Path', $scope) -split ';')
    }
    if ($env:LOCALAPPDATA) { $entries += (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links') }
    if ($env:ProgramFiles) { $entries += (Join-Path $env:ProgramFiles 'WinGet\Links') }
    $env:Path = (@($entries | Where-Object { $_ } | ForEach-Object {
        [Environment]::ExpandEnvironmentVariables($_.Trim().Trim('"'))
    } | Where-Object { $_ } | Select-Object -Unique)) -join ';'
}

function Get-SellEasyVersionOutput {
    param([string]$Path, [string]$Flag)
    $old = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $lines = & $Path $Flag 2>&1
        $code = $LASTEXITCODE
        if ($code -eq 0) { return (($lines | Out-String).Trim()) }
        Write-Verbose "Version command failed for $Path (exit $code): $($lines | Out-String)"
    } catch { } finally { $ErrorActionPreference = $old }
}

function Test-SellEasyTool {
    param([string]$Path, $Spec)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf -ErrorAction SilentlyContinue)) { return $false }
    if ((Split-Path -Leaf $Path) -ine [string]$Spec.exe) { return $false }
    if ($Spec.exe -eq 'python.exe' -and $Path -match '[\\/]WindowsApps[\\/]') { return $false }
    $output = Get-SellEasyVersionOutput -Path $Path -Flag $Spec.flag
    if (-not $output -or $output -notmatch $Spec.match) {
        Write-Verbose "Version mismatch for $Path : expected $($Spec.version); received $output"
        return $false
    }
    if ($Spec.exe -eq 'python.exe') {
        $old = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & $Path -I -c 'import struct,sys; raise SystemExit(0 if struct.calcsize(chr(80))==8 and sys.prefix==sys.base_prefix else 1)' 2>$null | Out-Null
            return ($LASTEXITCODE -eq 0)
        } catch { return $false } finally { $ErrorActionPreference = $old }
    }
    return $true
}

# Turn an installation directory, executable, or GUI shortcut target into
# candidate CLI paths. Only the executable named in the manifest is returned.
function Get-SellEasyCandidatePaths {
    param([string]$Location, [string]$Exe, [switch]$SearchChildren)
    if (-not $Location) { return }
    try {
        $p = [Environment]::ExpandEnvironmentVariables($Location.Trim().Trim('"'))
        if (-not [IO.Path]::IsPathRooted($p)) { return }
        $p = [IO.Path]::GetFullPath($p)
        if (Test-Path -LiteralPath $p -PathType Leaf -ErrorAction SilentlyContinue) {
            if ((Split-Path -Leaf $p) -ieq $Exe) { $p }
            $p = Split-Path -Parent $p
        }
        if (-not (Test-Path -LiteralPath $p -PathType Container -ErrorAction SilentlyContinue)) { return }
        foreach ($part in @('', 'bin', 'cmd', 'Scripts', 'current', 'current\bin', 'current\cmd', 'current\Scripts')) {
            $dir = if ($part) { Join-Path $p $part } else { $p }
            $file = Join-Path $dir $Exe
            if (Test-Path -LiteralPath $file -PathType Leaf -ErrorAction SilentlyContinue) { $file }
        }
        if ($SearchChildren) {
            # Search only a known package directory (or a user-selected root),
            # not an entire drive or the whole profile.
            Get-ChildItem -LiteralPath $p -Recurse -Depth 4 -File -Filter $Exe -ErrorAction SilentlyContinue |
                ForEach-Object { $_.FullName }
        }
    } catch { Write-Verbose "Cannot inspect location $Location : $_" }
}

function Select-SellEasyVerifiedCandidate {
    param([string[]]$Candidates, $Spec)
    foreach ($candidate in @($Candidates | Where-Object { $_ } | Select-Object -Unique)) {
        try {
            if (-not [IO.Path]::IsPathRooted($candidate)) { continue }
            $p = [IO.Path]::GetFullPath($candidate)
            if (Test-SellEasyTool -Path $p -Spec $Spec) {
                Write-Verbose "Verified candidate: $p"
                return (Get-Item -LiteralPath $p).FullName
            }
            Write-Verbose "Rejected candidate (missing, incompatible or not runnable): $p"
        } catch { Write-Verbose "Cannot verify $candidate : $_" }
    }
}

# Extract a path from DisplayIcon/UninstallString without ever executing it.
function Get-SellEasyRegisteredExecutable {
    param([string]$Value)
    if (-not $Value) { return }
    $value = [Environment]::ExpandEnvironmentVariables($Value.Trim())
    if ($value -match '^"([^"\r\n]+\.exe)"') { $Matches[1] }
    elseif ($value -match '^(.+?\.exe)(?:[,\s]|$)') { $Matches[1] }
}

function Find-SellEasyTool {
    param([string]$Name, $Spec, [string]$Root, [string]$ExplicitPath, [string]$SavedPath, [string]$SearchRoot)
    $exe = [string]$Spec.exe
    if ($ExplicitPath) {
        $p = [Environment]::ExpandEnvironmentVariables($ExplicitPath.Trim().Trim('"'))
        $p = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($p)
        if (Test-Path -LiteralPath $p -PathType Leaf) {
            # Accept a GUI darktable.exe path, but verify its sibling CLI.
            if ((Split-Path -Leaf $p) -ieq $exe) {
                $explicitCandidates = @($p)
            } elseif ($Name -eq 'darktable' -and (Split-Path -Leaf $p) -ieq 'darktable.exe') {
                $explicitCandidates = @(Get-SellEasyCandidatePaths -Location $p -Exe $exe)
            } else { $explicitCandidates = @() }
        } else {
            $explicitCandidates = @(Get-SellEasyCandidatePaths -Location $p -Exe $exe -SearchChildren)
        }
        $found = Select-SellEasyVerifiedCandidate -Candidates $explicitCandidates -Spec $Spec
        if ($found) { return $found }
        throw "Explicit $Name path is missing or incompatible: $ExplicitPath (expected $exe $($Spec.version))."
    }

    $folder = switch ($Name) {
        python_runtime { 'python' }
        default { $Name }
    }
    $patterns = @{
        git='(?i)^Git(?:\b|[-_.\d])'; uv='(?i)^uv(?:\b|[-_.\d])';
        python_runtime='(?i)^(?:Python|CPython)(?:\b|[-_.\d])';
        darktable='(?i)^darktable'; imagemagick='(?i)^ImageMagick'; exiftool='(?i)^ExifTool'
    }
    $pattern = $patterns[$Name]
    $tools = Join-Path $Root 'components\tools'
    $local = Join-Path $Root '.selleasy'

    # 1. Prefer already installed project-local tools, including legacy builds.
    $localCandidates = @(
        Get-SellEasyCandidatePaths -Location (Join-Path $tools $folder) -Exe $exe -SearchChildren
        if ($Name -eq 'python_runtime') {
            Get-SellEasyCandidatePaths -Location (Join-Path $local 'python') -Exe $exe -SearchChildren
            Get-SellEasyCandidatePaths -Location (Join-Path $tools 'python_runtime') -Exe $exe -SearchChildren
        }
        if ($Name -eq 'uv') {
            Get-SellEasyCandidatePaths -Location (Join-Path $local 'uv-bootstrap\Scripts') -Exe $exe
        }
        foreach ($dir in @(Get-ChildItem -LiteralPath $tools -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $pattern -and $_.Name -ne $folder })) {
            Get-SellEasyCandidatePaths -Location $dir.FullName -Exe $exe -SearchChildren
        }
    )
    $found = Select-SellEasyVerifiedCandidate -Candidates $localCandidates -Spec $Spec
    if ($found) { return $found }

    # 2. Remember a previously selected location, and accept a user-supplied
    # search directory for portable tools outside the usual install roots.
    if ($SavedPath) {
        $found = Select-SellEasyVerifiedCandidate -Candidates @($SavedPath) -Spec $Spec
        if ($found) { return $found }
    }
    if ($SearchRoot) {
        $p = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath([Environment]::ExpandEnvironmentVariables($SearchRoot))
        if (-not (Test-Path -LiteralPath $p -PathType Container)) { throw "ToolSearchRoot is not a directory: $p" }
        $found = Select-SellEasyVerifiedCandidate -Candidates @(Get-SellEasyCandidatePaths -Location $p -Exe $exe -SearchChildren) -Spec $Spec
        if ($found) { return $found }
    }

    # 3. Current and persisted PATH (which can differ in a running shell).
    $candidates = @(
        Get-Command $exe -CommandType Application -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source }
        foreach ($scope in @('Process','User','Machine')) {
            foreach ($entry in ([Environment]::GetEnvironmentVariable('Path', $scope) -split ';')) {
                Get-SellEasyCandidatePaths -Location $entry -Exe $exe
            }
        }
    )
    $found = Select-SellEasyVerifiedCandidate -Candidates $candidates -Spec $Spec
    if ($found) { return $found }

    # 4. Installed-program registrations. DisplayIcon and UninstallString often
    # reveal a custom installation folder even when InstallLocation is empty.
    $locations = New-Object 'System.Collections.Generic.List[string]'
    foreach ($hive in @('HKCU:', 'HKLM:')) {
        foreach ($branch in @('Software\Microsoft\Windows\CurrentVersion','Software\WOW6432Node\Microsoft\Windows\CurrentVersion')) {
            $aliases = @($exe)
            if ($Name -eq 'darktable') { $aliases += 'darktable.exe' }
            foreach ($alias in $aliases) {
                $key = Get-Item -LiteralPath "$hive\$branch\App Paths\$alias" -ErrorAction SilentlyContinue
                if ($key) {
                    $value = [string]$key.GetValue('')
                    if ($value) { $locations.Add($value) }
                    foreach ($entry in (([string]$key.GetValue('Path')) -split ';')) {
                        if ($entry) { $locations.Add($entry) }
                    }
                }
            }
            foreach ($key in @(Get-ChildItem -LiteralPath "$hive\$branch\Uninstall" -ErrorAction SilentlyContinue)) {
                $item = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
                if (-not $item.DisplayName -or $item.DisplayName -notmatch $pattern) { continue }
                if ($item.InstallLocation) { $locations.Add([string]$item.InstallLocation) }
                foreach ($raw in @($item.DisplayIcon, $item.UninstallString, $item.QuietUninstallString)) {
                    $registered = Get-SellEasyRegisteredExecutable -Value $raw
                    if ($registered -and [IO.Path]::IsPathRooted($registered)) {
                        $locations.Add($registered)
                    }
                }
            }
        }
        if ($Name -eq 'python_runtime') {
            foreach ($branch in @('Software\Python\PythonCore','Software\WOW6432Node\Python\PythonCore')) {
                foreach ($tag in @(Get-ChildItem -LiteralPath "$hive\$branch" -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^3\.14($|[-.])' })) {
                    $key = Get-Item -LiteralPath ($tag.PSPath + '\InstallPath') -ErrorAction SilentlyContinue
                    if ($key) {
                        foreach ($p in @($key.GetValue('ExecutablePath'), $key.GetValue(''))) {
                            if ($p) { $locations.Add([string]$p) }
                        }
                    }
                }
            }
        }
    }
    $found = Select-SellEasyVerifiedCandidate -Candidates @(
        foreach ($location in @($locations | Select-Object -Unique)) {
            Get-SellEasyCandidatePaths -Location $location -Exe $exe
        }
    ) -Spec $Spec
    if ($found) { return $found }

    # 5. Standard program directories, user-specific/portable installations,
    # Scoop, Chocolatey, and WinGet. Search only matching package folders.
    $bases = @($env:ProgramFiles, $env:ProgramW6432, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA, $env:APPDATA)
    if ($env:LOCALAPPDATA) {
        $bases += (Join-Path $env:LOCALAPPDATA 'Programs')
        $bases += (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages')
    }
    if ($env:ProgramFiles) { $bases += (Join-Path $env:ProgramFiles 'WinGet\Packages') }
    if ($env:USERPROFILE) {
        foreach ($part in @('Apps','Tools','Applications','Programs','scoop\apps')) { $bases += (Join-Path $env:USERPROFILE $part) }
    }
    if ($env:SCOOP) { $bases += (Join-Path $env:SCOOP 'apps') }
    if ($env:SCOOP_GLOBAL) { $bases += (Join-Path $env:SCOOP_GLOBAL 'apps') }
    if ($env:ChocolateyInstall) { $bases += (Join-Path $env:ChocolateyInstall 'lib') }
    if ($env:ProgramData) {
        $bases += (Join-Path $env:ProgramData 'scoop\apps')
        $bases += (Join-Path $env:ProgramData 'chocolatey\lib')
    }
    if ($env:SystemDrive) {
        $bases += (Join-Path ($env:SystemDrive + '\') 'Tools')
        $bases += (Join-Path ($env:SystemDrive + '\') 'Apps')
    }
    $candidates = @(
        foreach ($base in @($bases | Where-Object { $_ } | Select-Object -Unique)) {
            if (-not (Test-Path -LiteralPath $base -PathType Container -ErrorAction SilentlyContinue)) { continue }
            Get-SellEasyCandidatePaths -Location $base -Exe $exe
            foreach ($dir in @(Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $pattern -or $_.Name -like ($Spec.id + '_*') })) {
                Get-SellEasyCandidatePaths -Location $dir.FullName -Exe $exe -SearchChildren
            }
        }
        if ($env:USERPROFILE) {
            foreach ($part in @('.local\bin','bin','.cargo\bin','scoop\shims','AppData\Roaming\Python\Python314\Scripts')) {
                Get-SellEasyCandidatePaths -Location (Join-Path $env:USERPROFILE $part) -Exe $exe
            }
        }
        if ($env:ChocolateyInstall) { Get-SellEasyCandidatePaths -Location (Join-Path $env:ChocolateyInstall 'bin') -Exe $exe }
        if ($env:LOCALAPPDATA) { Get-SellEasyCandidatePaths -Location (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links') -Exe $exe }
        if ($env:ProgramFiles) { Get-SellEasyCandidatePaths -Location (Join-Path $env:ProgramFiles 'WinGet\Links') -Exe $exe }
    )
    $found = Select-SellEasyVerifiedCandidate -Candidates $candidates -Spec $Spec
    if ($found) { return $found }

    # 6. Start menu shortcuts may be the only registration for a GUI app.
    # Read shortcut targets, never launch the shortcut or its arguments.
    $shell = $null
    try {
        $shell = New-Object -ComObject WScript.Shell
        $shortcutRoots = @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('CommonPrograms'))
        $candidates = @(
            foreach ($base in @($shortcutRoots | Where-Object { $_ } | Select-Object -Unique)) {
                foreach ($link in @(Get-ChildItem -LiteralPath $base -Recurse -File -Filter '*.lnk' -ErrorAction SilentlyContinue | Where-Object { $_.BaseName -match $pattern -or $_.Directory.Name -match $pattern })) {
                    $target = $shell.CreateShortcut($link.FullName).TargetPath
                    Get-SellEasyCandidatePaths -Location $target -Exe $exe
                }
            }
        )
        $found = Select-SellEasyVerifiedCandidate -Candidates $candidates -Spec $Spec
        if ($found) { return $found }
    } catch { Write-Verbose "Start menu discovery unavailable: $_" }
    finally { if ($shell) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shell) } }
}

function Set-SellEasyToolEnvironment {
    param([string]$Root, $Config, [switch]$SkipExifTool)
    $dirs = @()
    $venv = Join-Path $Root 'components\tools\photo-xmp\Scripts'
    foreach ($name in @('darktable','imagemagick','exiftool','uv','git','python_runtime')) {
        if ($SkipExifTool -and $name -eq 'exiftool') { continue }
        $p = [string]$Config.$name
        if (-not $p -or -not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "Missing configured $name executable. Rerun install.cmd." }
        $dirs += (Split-Path -Parent $p)
    }
    $legacy = [IO.Path]::GetFullPath((Join-Path $Root 'components\tools')).TrimEnd('\') + '\'
    $rest = @($env:Path -split ';' | Where-Object { $_ -and -not $_.Trim('"').StartsWith($legacy, [StringComparison]::OrdinalIgnoreCase) })
    $env:Path = (@(@($venv) + $dirs + $rest | Select-Object -Unique)) -join ';'
    $env:PHOTO_XMP_SKILL_DIR = Join-Path $Root '.agents\skills\se-photo-xmp-editing'
    $env:SE_BACKGROUND_PYTHON = Join-Path $Root '.selleasy\rembg\Scripts\python.exe'
    $env:FONTCONFIG_FILE = Join-Path $Root 'components\tools\fontconfig\fonts.conf'
    $env:UV_CACHE_DIR = Join-Path $Root '.selleasy\uv-cache'
    $env:PYTHONUTF8 = '1'
}
