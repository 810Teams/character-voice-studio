# Create a per-user Windows setup and a source archive in dist. No access to private work is needed.
[CmdletBinding()]
param([string]$Version, [switch]$Offline)
$ErrorActionPreference = 'Stop'
if ($Version -and $Version -notmatch '^[0-9]{1,4}(\.[0-9]{1,4}){3}$') { throw 'Use a four-part version such as 0.1.0.0.' }
if (!(Get-Command uv.exe -ErrorAction SilentlyContinue)) { throw 'Install uv for Windows as described in the build guide.' }
$cache = Join-Path $PSScriptRoot 'App\.cache\installer'
[IO.Directory]::CreateDirectory($cache) | Out-Null
if ((Get-Item -Force -LiteralPath $cache).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Use a regular local installer cache.' }
$previous = $env:UV_CACHE_DIR
$env:UV_CACHE_DIR = Join-Path $cache 'uv'
try {
    $options = @('--no-config','--no-progress')
    if ($Offline) { $options += '--offline' }
    $python = & uv.exe @options python find 3.12
    if ($LASTEXITCODE) { throw 'Install the build interpreter with uv python install 3.12 first.' }
    & (Join-Path $PSScriptRoot 'Build.ps1') -Offline:$Offline
    $builtVersion = (Get-Item -LiteralPath (Join-Path $PSScriptRoot 'Voice Studio.exe')).VersionInfo.ProductVersion
    $hostVersion = (Get-Item -LiteralPath (Join-Path $PSScriptRoot 'App\tools\desktop\VoiceStudio.exe')).VersionInfo.ProductVersion
    if ($hostVersion -ne $builtVersion -or ($Version -and $Version -ne $builtVersion)) {
        throw 'The requested version must match both executables. Check App\tools\desktop\Version.cs.'
    }
    $arguments = @('-I','-B','-X','utf8',(Join-Path $PSScriptRoot 'installer\build.py'),'--version',$builtVersion)
    if ($Offline) { $arguments += '--offline' }
    & $python @arguments
    if ($LASTEXITCODE) { throw 'The installer build did not finish.' }
} finally { $env:UV_CACHE_DIR = $previous }
