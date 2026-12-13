# Load verified tool locations in the current PowerShell process.
[CmdletBinding()]
param([switch]$SkipExifTool)
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
. (Join-Path $PSScriptRoot 'Resolve-PhotoTools.ps1')
$configPath = Join-Path $root '.selleasy/tools.json'
if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) { throw 'SellEasy tool configuration is missing. Run install.cmd first.' }
$config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
Update-SellEasyProcessPath
Set-SellEasyToolEnvironment -Root $root -Config $config -SkipExifTool:$SkipExifTool
