# No package installation, network access, or real tool execution is required.
# Run on Windows PowerShell: powershell -NoProfile -File .\tests\Test-ToolDiscovery.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
foreach ($relative in @('Install-SellEasy.ps1','Test-SellEasy.ps1','components/scripts/Resolve-PhotoTools.ps1')) {
    $tokens = $null
    $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $root $relative), [ref]$tokens, [ref]$errors)
    if ($errors.Count) { throw "Syntax error in ${relative}: $($errors | Out-String)" }
}
. (Join-Path $root 'components/scripts/Resolve-PhotoTools.ps1')
$lock = Get-Content -LiteralPath (Join-Path $root 'dependencies/tools.json') -Raw | ConvertFrom-Json
$sandbox = Join-Path ([IO.Path]::GetTempPath()) ('selleasy-resolver-test-' + [guid]::NewGuid().ToString('N'))
$fixtureRoot = Join-Path $sandbox 'project'
$verified = @{}

# Stub only the native executable/version probe. The resolver itself is real.
function Test-SellEasyTool {
    param([string]$Path, $Spec)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    return ($verified[$Path] -eq [string]$Spec.exe)
}
function New-FixtureExe {
    param([string]$Path, [switch]$Compatible)
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    New-Item -ItemType File -Force -Path $Path | Out-Null
    $full = (Get-Item -LiteralPath $Path).FullName
    if ($Compatible) { $verified[$full] = Split-Path -Leaf $full }
    return $full
}
function Assert-Path {
    param([string]$Actual, [string]$Expected, [string]$Case)
    if ($Actual -ine $Expected) { throw "$Case : expected '$Expected', got '$Actual'" }
    Write-Host "PASS: $Case"
}
try {
    $layouts = @{
        git='components/tools/git/cmd/git.exe';
        uv='components/tools/uv/uv.exe';
        python_runtime='.selleasy/python/cpython-3.14.0-windows-x86_64-none/python.exe';
        darktable='components/tools/darktable/bin/darktable-cli.exe';
        imagemagick='components/tools/imagemagick/magick.exe';
        exiftool='components/tools/exiftool/ExifTool.exe'
    }
    foreach ($name in @('python_runtime','uv','git','darktable','imagemagick','exiftool')) {
        $spec = $lock.$name
        $localExe = New-FixtureExe -Path (Join-Path $fixtureRoot $layouts[$name]) -Compatible
        $custom = New-FixtureExe -Path (Join-Path $sandbox ("custom/$name/bin/" + $spec.exe)) -Compatible
        $actual = Find-SellEasyTool -Name $name -Spec $spec -Root $fixtureRoot -SavedPath $custom
        Assert-Path $actual $localExe "$name prefers existing project tool over saved system location"
        $actual = Find-SellEasyTool -Name $name -Spec $spec -Root $fixtureRoot -ExplicitPath $custom
        Assert-Path $actual $custom "$name accepts explicit override"
        $verified.Remove($localExe)
        $actual = Find-SellEasyTool -Name $name -Spec $spec -Root $fixtureRoot -SavedPath $custom
        Assert-Path $actual $custom "$name rejects incompatible local tool and reuses saved path"
        $actual = Find-SellEasyTool -Name $name -Spec $spec -Root $fixtureRoot -SearchRoot (Join-Path $sandbox 'custom')
        Assert-Path $actual $custom "$name finds an unregistered custom installation"
    }
    $gui = New-FixtureExe -Path (Join-Path $sandbox 'custom/darktable/bin/darktable.exe')
    $cli = Join-Path (Split-Path -Parent $gui) 'darktable-cli.exe'
    $actual = Find-SellEasyTool -Name darktable -Spec $lock.darktable -Root $fixtureRoot -ExplicitPath $gui
    Assert-Path $actual $cli 'darktable GUI override resolves to the CLI'
    $uv = New-FixtureExe -Path (Join-Path $fixtureRoot '.selleasy/uv-bootstrap/Scripts/uv.exe') -Compatible
    $actual = Find-SellEasyTool -Name uv -Spec $lock.uv -Root $fixtureRoot
    Assert-Path $actual $uv 'pip-bootstrap uv is discovered on subsequent runs'
    $threw = $false
    try { $null = Find-SellEasyTool -Name darktable -Spec $lock.darktable -Root $fixtureRoot -ExplicitPath (Join-Path $sandbox 'missing.exe') } catch { $threw = $true }
    if (-not $threw) { throw 'Invalid explicit override was not rejected.' }
    Write-Host 'PASS: invalid explicit override is rejected'
    Write-Host 'Tool discovery regression checks passed.' -ForegroundColor Green
} finally {
    if (Test-Path -LiteralPath $sandbox) { Remove-Item -LiteralPath $sandbox -Recurse -Force }
}
