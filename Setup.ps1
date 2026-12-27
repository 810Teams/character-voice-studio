# Voice Studio for Windows x64. This script is scoped to this installation.
[CmdletBinding()]
param(
    [switch]$CpuOnly,
    [switch]$RepairEnvironments,
    [switch]$LocalAudioTools,
    [switch]$DownloadModels,
    [switch]$Offline
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$homeDir = $PSScriptRoot
$appDir = Join-Path $homeDir 'App'
if ($DownloadModels -and $Offline) { throw 'Choose either -Offline or -DownloadModels.' }
if (Test-Path -LiteralPath (Join-Path $appDir 'Python\installed.flag')) { throw 'Use Voice Studio.exe to set up the installer edition.' }
$cacheDir = Join-Path $appDir '.cache\setup'
$binDir = Join-Path $appDir 'bin'
if (![Environment]::Is64BitOperatingSystem -or !$env:WINDIR) { throw 'Voice Studio needs 64-bit Windows.' }
if (!(Get-Command uv.exe -ErrorAction SilentlyContinue)) { throw 'Install uv for Windows as described in README.md, then reopen PowerShell.' }

function Invoke-StudioUv {
    & uv.exe --no-config @args
    if ($LASTEXITCODE -ne 0) { throw "uv could not finish. See the preceding message." }
}

function Install-StudioEnvironment([string]$Name, [string]$LockFile) {
    $folder = Join-Path $homeDir $Name
    $python = Join-Path $folder 'Scripts\python.exe'
    if (Test-Path -LiteralPath $folder) {
        $envFolder = Get-Item -Force -LiteralPath $folder
        if (($envFolder.Attributes -band [IO.FileAttributes]::ReparsePoint) -or !(Test-Path -LiteralPath (Join-Path $folder 'pyvenv.cfg'))) {
            throw "Expected an ordinary Studio Python environment in $folder"
        }
    }
    if ($RepairEnvironments -or !(Test-Path -LiteralPath $python)) {
        Invoke-StudioUv venv --no-project --allow-existing --relocatable --python 3.12 $folder
    }
    & $python -s -B -X utf8 -c "import pathlib, sys; assert sys.version_info[:2]==(3,12) and pathlib.Path(sys.prefix)==pathlib.Path(sys.argv[1])" $folder
    if ($LASTEXITCODE -ne 0) { throw 'Studio Python could not start. Install Python 3.12 with uv and run Setup.ps1 -RepairEnvironments.' }
    $pins = Join-Path $appDir $LockFile
    $pipFlags = @('pip','install','--python',$python,'--no-deps','--link-mode','copy')
    if ($Name -eq '.venv') {
        $engine = if ($CpuOnly) { 'cpu' } else { 'cu128' }
        $packages = Get-Content -LiteralPath $pins
        $torch = @($packages | Where-Object { $_ -match '^torch(audio)?==' } | ForEach-Object { $_ -replace '\+cu128$', "+$engine" })
        if ($torch.Count -ne 2) { throw 'Missing PyTorch pins.' }
        Invoke-StudioUv @pipFlags --default-index "https://download.pytorch.org/whl/$engine" @torch
        $other = Join-Path $cacheDir 'requirements-without-torch.txt'
        $packages | Where-Object { $_ -notmatch '^torch(audio)?==' } | Set-Content -LiteralPath $other -Encoding Ascii
        $pins = $other
    }
    Invoke-StudioUv @pipFlags -r $pins
    Invoke-StudioUv pip check --python $python
}

function Get-StudioToolArchive([string]$Name, [string]$Url, [string]$Digest) {
    $path = Join-Path $cacheDir $Name
    if ((Test-Path -LiteralPath $path) -and (Get-FileHash -LiteralPath $path).Hash -eq $Digest) { return $path }
    if ($Offline) { throw "Put the verified $Name in $cacheDir or run setup online." }
    Write-Host "Downloading $Name"
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $path
    if ($Name -eq 'sox-14.4.2-win32.zip' -and (Get-Item -LiteralPath $path).Length -lt 500000) {
        # SourceForge may serve an HTML page that redirects to the actual ZIP.
        $page = Get-Content -LiteralPath $path -Raw
        $uri = [Net.WebUtility]::HtmlDecode([regex]::Match($page,'(?i)url=(https://downloads\.sourceforge\.net/project/sox/sox/14\.4\.2/sox-14\.4\.2-win32\.zip\?[^"]+)"').Groups[1].Value)
        if ($uri) { Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $path }
    }
    if ((Get-FileHash -LiteralPath $path).Hash -ne $Digest) {
        throw "Unexpected checksum for $Name. See README.md for manual installation."
    }
    return $path
}

function Install-StudioTools {
    [IO.Directory]::CreateDirectory($binDir) | Out-Null
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (!(Test-Path -LiteralPath (Join-Path $binDir 'sox.exe')) -and ($LocalAudioTools -or !(Get-Command sox.exe -ErrorAction SilentlyContinue))) {
        $archive = Get-StudioToolArchive 'sox-14.4.2-win32.zip' 'https://downloads.sourceforge.net/project/sox/sox/14.4.2/sox-14.4.2-win32.zip' '8072CC147CF1A3B3713B8B97D6844BB9389E211AB9E1101E432193FAD6AE6662'
        $zip = [IO.Compression.ZipFile]::OpenRead($archive)
        try {
            foreach ($item in $zip.Entries) {
                if ($item.FullName -match '^sox-14\.4\.2/(?:sox\.exe|[a-z0-9_.-]+\.dll|LICENSE\.GPL\.txt)$') {
                    $dest = Join-Path $binDir $item.Name
                    if (!(Test-Path -LiteralPath $dest)) { [IO.Compression.ZipFileExtensions]::ExtractToFile($item,$dest,$false) }
                }
            }
        } finally { $zip.Dispose() }
    }
    if (!(Test-Path -LiteralPath (Join-Path $binDir 'ffmpeg.exe')) -and ($LocalAudioTools -or !(Get-Command ffmpeg.exe -ErrorAction SilentlyContinue))) {
        $archive = Get-StudioToolArchive 'ffmpeg-9.1-essentials_build.zip' 'https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip' 'B9BBBB3ACECE000CBEEC994F856649354E52C773807841E78908374B24D658FD'
        $zip = [IO.Compression.ZipFile]::OpenRead($archive)
        try {
            foreach ($file in @('bin/ffmpeg.exe','LICENSE')) {
                $item = $zip.GetEntry("ffmpeg-9.1-essentials_build/$file")
                $dest = Join-Path $binDir $(if ($file -eq 'LICENSE') {'FFmpeg-LICENSE.txt'} else {'ffmpeg.exe'})
                if (!(Test-Path -LiteralPath $dest)) { [IO.Compression.ZipFileExtensions]::ExtractToFile($item,$dest,$false) }
            }
        } finally { $zip.Dispose() }
    }
}

# Only set process-local variables. Never activate a shell environment or change PATH permanently.
$vars = @('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','CU_STUDIO_CHECK','UV_CACHE_DIR','UV_OFFLINE','UV_VENV_CLEAR','UV_PROJECT_ENVIRONMENT','UV_PYTHON','UV_PYTHON_PREFERENCE')
$previous = @{}
foreach ($key in $vars) {
    $previous[$key] = [Environment]::GetEnvironmentVariable($key,'Process')
    [Environment]::SetEnvironmentVariable($key,$null,'Process')
}
Push-Location -LiteralPath $homeDir
try {
    [IO.Directory]::CreateDirectory($cacheDir) | Out-Null
    $env:UV_CACHE_DIR = Join-Path $cacheDir 'uv'
    if ($Offline) { $env:UV_OFFLINE = 'true' }
    Install-StudioEnvironment '.venv' 'requirements.lock'
    Install-StudioEnvironment '.qa' 'requirements-qa.lock'
    Install-StudioTools
    $python = Join-Path $homeDir '.venv\Scripts\python.exe'
    if ($DownloadModels) {
        & $python -s -B -X utf8 'App\tools\fetch_models.py' --all
        if ($LASTEXITCODE -ne 0) { throw 'Model download did not finish. Run setup again to resume.' }
    }
    & (Join-Path $homeDir 'Build.ps1') -Offline:$Offline
    & $python -s -B -X utf8 'App\tools\fetch_models.py' --status
    if ($LASTEXITCODE -eq 2) {
        Write-Host 'Studio is built. Open Voice Studio.exe to choose when to download the speech models.'
        $global:LASTEXITCODE = 0
        return
    }
    if ($LASTEXITCODE -ne 0) { throw 'The local model check could not finish.' }
    & $python -s -B -X utf8 'App\tools\check_setup.py'
    if ($LASTEXITCODE -ne 0) { throw 'Setup did not pass the offline installation checks.' }
    Write-Host 'Ready. Open Voice Studio.exe to choose a recording device and create your first voice.'
} finally {
    Pop-Location
    foreach ($key in $vars) { [Environment]::SetEnvironmentVariable($key,$previous[$key],'Process') }
}
