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
    } catch { } finally { $ErrorActionPreference = $old }
}

function Test-SellEasyTool {
    param([string]$Path, $Spec)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf -ErrorAction SilentlyContinue)) { return $false }
    $output = Get-SellEasyVersionOutput -Path $Path -Flag $Spec.flag
    if (-not $output -or $output -notmatch $Spec.match) { return $false }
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

function Find-SellEasyTool {
    param([string]$Name, $Spec, [string]$Root, [string]$ExplicitPath)
    $exe = [string]$Spec.exe
    $candidates = New-Object 'System.Collections.Generic.List[string]'
    $directories = New-Object 'System.Collections.Generic.List[string]'
    if ($ExplicitPath) {
        $p = [Environment]::ExpandEnvironmentVariables($ExplicitPath.Trim('"'))
        if (Test-Path -LiteralPath $p -PathType Container) {
            $candidates.Add((Join-Path $p $exe))
            $candidates.Add((Join-Path $p "bin\$exe"))
        } else { $candidates.Add($p) }
        foreach ($candidate in $candidates) {
            if ((Split-Path -Leaf $candidate) -ieq $exe -and (Test-SellEasyTool -Path $candidate -Spec $Spec)) {
                return (Get-Item -LiteralPath $candidate).FullName
            }
        }
        throw "Explicit $Name path is missing or incompatible: $ExplicitPath"
    }
    # PATH may be stale. Also inspect both persisted scopes and registry.
    foreach ($cmd in @(Get-Command $exe -CommandType Application -All -ErrorAction SilentlyContinue)) { $candidates.Add($cmd.Source) }
    foreach ($scope in @('Process','User','Machine')) {
        foreach ($entry in ([Environment]::GetEnvironmentVariable('Path', $scope) -split ';')) {
            if ($entry) { $directories.Add([Environment]::ExpandEnvironmentVariables($entry.Trim().Trim('"'))) }
        }
    }
    $patterns = @{
        git='(?i)\bGit\b'; uv='(?i)\buv\b'; python_runtime='(?i)Python 3\.14';
        darktable='(?i)darktable'; imagemagick='(?i)ImageMagick'; exiftool='(?i)ExifTool'
    }
    foreach ($hive in @('HKCU:', 'HKLM:')) {
        foreach ($branch in @('Software\Microsoft\Windows\CurrentVersion','Software\WOW6432Node\Microsoft\Windows\CurrentVersion')) {
            foreach ($alias in @($exe, $(if ($Name -eq 'darktable') { 'darktable.exe' }))) {
                if (-not $alias) { continue }
                $key = Get-Item -LiteralPath "$hive\$branch\App Paths\$alias" -ErrorAction SilentlyContinue
                if ($key) {
                    $value = [Environment]::ExpandEnvironmentVariables(([string]$key.GetValue('')).Trim('"'))
                    if ($value) { $directories.Add((Split-Path -Parent $value)) }
                }
            }
            foreach ($key in @(Get-ChildItem -LiteralPath "$hive\$branch\Uninstall" -ErrorAction SilentlyContinue)) {
                $item = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
                if ($item.DisplayName -and $item.DisplayName -match $patterns[$Name] -and $item.InstallLocation) {
                    $directories.Add([Environment]::ExpandEnvironmentVariables(([string]$item.InstallLocation).Trim('"')))
                }
            }
        }
        if ($Name -eq 'python_runtime') {
            foreach ($branch in @('Software\Python\PythonCore','Software\WOW6432Node\Python\PythonCore')) {
                foreach ($tag in @(Get-ChildItem -LiteralPath "$hive\$branch" -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^3\.14($|[-.])' })) {
                    $key = Get-Item -LiteralPath ($tag.PSPath + '\InstallPath') -ErrorAction SilentlyContinue
                    if ($key) {
                        $p = [string]$key.GetValue('ExecutablePath')
                        if ($p) { $candidates.Add($p) }
                        $p = [string]$key.GetValue('')
                        if ($p) { $directories.Add($p) }
                    }
                }
            }
        }
    }
    $bases = @($env:ProgramFiles, $env:ProgramW6432, ${env:ProgramFiles(x86)})
    if ($env:LOCALAPPDATA) { $bases += (Join-Path $env:LOCALAPPDATA 'Programs') }
    foreach ($base in @($bases | Where-Object { $_ } | Select-Object -Unique)) {
        $relative = switch ($Name) {
            git { 'Git\cmd'; 'Git\bin' }
            uv { 'uv'; 'uv\bin' }
            python_runtime { 'Python\Python314'; 'Python314' }
            darktable { 'darktable\bin'; 'darktable' }
            exiftool { 'ExifTool'; 'ExifTool\bin' }
            imagemagick { 'ImageMagick' }
        }
        foreach ($part in $relative) { $directories.Add((Join-Path $base $part)) }
        if ($Name -eq 'imagemagick') {
            foreach ($dir in @(Get-ChildItem -LiteralPath $base -Directory -Filter 'ImageMagick*' -ErrorAction SilentlyContinue)) { $directories.Add($dir.FullName) }
        }
    }
    if ($env:USERPROFILE) {
        $directories.Add((Join-Path $env:USERPROFILE '.local\bin'))
        $directories.Add((Join-Path $env:USERPROFILE 'scoop\shims'))
    }
    $wingetRoots = @()
    if ($env:LOCALAPPDATA) { $wingetRoots += (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet') }
    if ($env:ProgramFiles) { $wingetRoots += (Join-Path $env:ProgramFiles 'WinGet') }
    foreach ($base in $wingetRoots) {
        $directories.Add((Join-Path $base 'Links'))
        $packages = Join-Path $base 'Packages'
        foreach ($dir in @(Get-ChildItem -LiteralPath $packages -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -like ($Spec.id + '_*') })) {
            $directories.Add($dir.FullName)
            foreach ($file in @(Get-ChildItem -LiteralPath $dir.FullName -Recurse -File -Filter $exe -ErrorAction SilentlyContinue)) { $candidates.Add($file.FullName) }
        }
    }
    foreach ($dir in @($directories | Where-Object { $_ } | Select-Object -Unique)) {
        foreach ($sub in @('', 'bin', 'cmd')) {
            try {
                $p = if ($sub) { Join-Path $dir $sub } else { $dir }
                $candidates.Add((Join-Path $p $exe))
            } catch { }
        }
    }
    # Never accidentally select the previous portable installation or a venv.
    $legacy = [IO.Path]::GetFullPath((Join-Path $Root 'components\tools')).TrimEnd('\') + '\'
    foreach ($p in @($candidates | Select-Object -Unique)) {
        try {
            if (-not [IO.Path]::IsPathRooted($p)) { continue }
            $p = [IO.Path]::GetFullPath($p)
            if ($p.StartsWith($legacy, [StringComparison]::OrdinalIgnoreCase)) { continue }
            if ($Name -eq 'python_runtime' -and $p -match '\\WindowsApps\\') { continue }
            if (Test-SellEasyTool -Path $p -Spec $Spec) { return (Get-Item -LiteralPath $p).FullName }
        } catch { }
    }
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
    $env:PHOTO_XMP_SKILL_DIR = Join-Path $Root '.agents\skills\photo-xmp-editing'
    $env:FONTCONFIG_FILE = Join-Path $Root 'components\tools\fontconfig\fonts.conf'
    $env:UV_CACHE_DIR = Join-Path $Root '.selleasy\uv-cache'
    $env:PYTHONUTF8 = '1'
}
