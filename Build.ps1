# Build both Windows GUI executables without Visual Studio or Python packaging.
[CmdletBinding()]
param([string]$WebViewPackage, [switch]$Offline)
$ErrorActionPreference = 'Stop'
$desktop = Join-Path $PSScriptRoot 'App\tools\desktop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $compiler)) { throw 'Install the 64-bit .NET Framework 4.8 developer tools first.' }
$version = '1.0.3537.50'
$expected = '5EA526BBD728ADDA0DA4D31219267E96460494A427E4894C4E09D9F320F4B9AA'
$entries = @('lib/net462/Microsoft.Web.WebView2.Core.dll', 'lib/net462/Microsoft.Web.WebView2.WinForms.dll',
             'runtimes/win-x64/native/WebView2Loader.dll', 'LICENSE.txt', 'NOTICE.txt')
$missing = $entries | Where-Object { !(Test-Path -LiteralPath (Join-Path $desktop ([IO.Path]::GetFileName($_)))) }
if ($missing -or $WebViewPackage) {
    if (!$WebViewPackage) {
        $cache = Join-Path $PSScriptRoot 'App\.cache\build'
        [IO.Directory]::CreateDirectory($cache) | Out-Null
        $WebViewPackage = Join-Path $cache "WebView2.$version.nupkg"
        if (!(Test-Path -LiteralPath $WebViewPackage) -or (Get-FileHash -LiteralPath $WebViewPackage).Hash -ne $expected) {
            if ($Offline) { throw 'Supply a local WebView2 SDK through -WebViewPackage or run setup online once.' }
            $uri = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg"
            Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $WebViewPackage
        }
    }
    if ((Get-FileHash -LiteralPath $WebViewPackage -Algorithm SHA256).Hash -ne $expected) { throw 'Unexpected WebView2 SDK checksum.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $WebViewPackage).Path)
    try {
        foreach ($entry in $entries) {
            $out = Join-Path $desktop ([IO.Path]::GetFileName($entry))
            [IO.Compression.ZipFileExtensions]::ExtractToFile($zip.GetEntry($entry), $out, $true)
        }
    } finally { $zip.Dispose() }
}

# Create the wave icon from source for a clean checkout.
$icon = Join-Path $desktop 'Studio.ico'
if (!(Test-Path -LiteralPath $icon)) {
    Add-Type -AssemblyName System.Drawing
    $stream = [IO.MemoryStream]::new()
    $bitmap = [Drawing.Bitmap]::new(128,128)
    $canvas = [Drawing.Graphics]::FromImage($bitmap)
    $brush = [Drawing.Drawing2D.LinearGradientBrush]::new([Drawing.Rectangle]::new(0,0,128,128),
        [Drawing.Color]::FromArgb(192,166,255),[Drawing.Color]::FromArgb(134,228,211),52.0)
    $pen = [Drawing.Pen]::new([Drawing.Color]::FromArgb(27,25,45),9)
    $writer = $null
    try {
        $canvas.SmoothingMode = 'AntiAlias'
        $canvas.FillRectangle($brush,24,0,80,128)
        $canvas.FillRectangle($brush,0,24,128,80)
        foreach ($left in 0,80) { foreach ($top in 0,80) { $canvas.FillEllipse($brush,$left,$top,48,48) } }
        $pen.StartCap = $pen.EndCap = 'Round'
        foreach ($i in -2,-1,0,1,2) {
            $h = 36 - 12*[Math]::Abs($i)
            $canvas.DrawLine($pen,64+$i*16,64-$h,64+$i*16,64+$h)
        }
        $bitmap.Save($stream,[Drawing.Imaging.ImageFormat]::Png)
        $writer = [IO.BinaryWriter]::new([IO.File]::Open($icon, [IO.FileMode]::CreateNew))
        $writer.Write([byte[]](0,0,1,0,1,0,128,128,0,0,1,0,32,0))
        $writer.Write([int]$stream.Length)
        $writer.Write([int]22)
        $writer.Write($stream.ToArray())
    } finally {
        if ($writer) { $writer.Dispose() }
        $stream.Dispose()
        $pen.Dispose()
        $brush.Dispose()
        $canvas.Dispose()
        $bitmap.Dispose()
    }
}
Push-Location -LiteralPath $desktop
try {
    $gui = @('/nologo','/target:winexe','/optimize+','/platform:x64','/win32icon:Studio.ico',
             '/reference:System.dll','/reference:System.Core.dll','/reference:System.Windows.Forms.dll')
    & $compiler @gui /reference:System.Web.Extensions.dll /reference:Microsoft.CSharp.dll /reference:System.Drawing.dll /reference:Microsoft.Web.WebView2.Core.dll /reference:Microsoft.Web.WebView2.WinForms.dll /out:VoiceStudio.exe Studio.cs FolderWindow.cs Version.cs
    if ($LASTEXITCODE -ne 0) { throw 'Cannot build the desktop host. Close Studio and check the compiler messages.' }
    & $compiler @gui "/out:$PSScriptRoot\Voice Studio.exe" Launcher.cs Version.cs
    if ($LASTEXITCODE -ne 0) { throw 'Cannot build the launcher.' }
} finally { Pop-Location }
Write-Host "Built $PSScriptRoot\Voice Studio.exe"
