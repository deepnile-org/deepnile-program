# Builds dn-shell, the window's frame on Windows (docs/program-spec.md 27), with MSVC. The WebView2 SDK is the NuGet
# package Microsoft.Web.WebView2 1.0.3719.77 already in this PC's package cache (a BSD-style licence): nothing is
# downloaded, and the build stops unless its two files are the pinned ones.
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\app\shell\win\build-msvc.ps1 -Name p5
param([Parameter(Mandatory = $true)][string]$Name, [string]$Sdk = "$env:USERPROFILE\.nuget\packages\microsoft.web.webview2\1.0.3719.77")
$ErrorActionPreference = 'Stop'
$pins = @{ "build\native\include\WebView2.h" = "52174d99459f6c01927eb61671c22600e0aedbcdf59d38db36f52c32a6b55d61";
           "build\native\x64\WebView2LoaderStatic.lib" = "055e4cf9c33c4e23081f42bda2ecc15eed92bb5654f8fb9b1e4f3a5269e68960" }
foreach ($k in $pins.Keys) {
    $p = Join-Path $Sdk $k
    if (-not (Test-Path $p)) { "the WebView2 SDK file $k is not at $Sdk"; exit 2 }
    $h = (Get-FileHash -Algorithm SHA256 $p).Hash.ToLower()
    if ($h -ne $pins[$k]) { "the WebView2 SDK file $k is not the pinned one ($h)"; exit 2 }
}
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$dump = cmd /c "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul 2>&1 && set"
foreach ($l in $dump) { if ($l -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2]) } }
$H = $PSScriptRoot; $O = Join-Path $H "out"; New-Item -ItemType Directory -Force $O | Out-Null
$exe = Join-Path $O "dn-shell-$Name.exe"
Push-Location $O
rc /nologo /fo "$O\dn_shell.res" "$H\dn_shell.rc"
if ($LASTEXITCODE -ne 0) { Pop-Location; "the icon resource: exit $LASTEXITCODE"; exit $LASTEXITCODE }
cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS /I "$Sdk\build\native\include" "$H\dn_shell.cpp" "$Sdk\build\native\x64\WebView2LoaderStatic.lib" "$O\dn_shell.res" /Fe:$exe /link /SUBSYSTEM:WINDOWS /MANIFEST:EMBED "/MANIFESTINPUT:$H\dn_shell.manifest" /MANIFESTUAC:NO
$code = $LASTEXITCODE
Pop-Location
"build exit $code"
if ($code -ne 0) { exit $code }
"built $exe"
