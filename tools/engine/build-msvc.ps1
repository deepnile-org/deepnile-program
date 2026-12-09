# Builds dn-engine on this PC with MSVC (docs/program-spec.md 24): C++17, the C runtime linked in (/MT: the .exe
# needs nothing installed), as tools\mt-link\build-msvc.ps1 builds mt-node. A new binary gets a new name, and its
# --selftest says its version.
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\engine\build-msvc.ps1 -Name p2
param([Parameter(Mandatory = $true)][string]$Name)
$ErrorActionPreference = 'Stop'
# section 51, step 6 (OS-I1): the core names no Windows header and no Windows call; only os_win.inc does, behind os.h.
# The build stops (exit 3) and names each line otherwise. os.h is the seam itself; the network's headers are theirs.
$core = @("dn_engine.cpp", "json.h", "tuf.h", "tufhttp.h", "fetch.h", "part.h", "history.h", "histseal.h", "link.h", "serve.h") +
        @(Get-ChildItem -Path $PSScriptRoot -Filter "*.inc" | Where-Object { $_.Name -notin @("os_win.inc", "os_linux.inc") } | ForEach-Object { $_.Name })
$winre = '#\s*include\s*<(windows|winsock2|ws2tcpip|bcrypt|sddl|shlobj|shellapi|dxgi\w*|shlwapi|wincrypt|winhttp|netlistmgr|wrl\w*|io|direct|objbase|winreg|winbase|winuser)\.h>' +
         '|#\s*pragma\s+comment|\b(wstring|wchar_t|HANDLE|DWORD|SecureZeroMemory|GetTickCount64|CreateFileW|CreateDirectoryW|DeleteFileW|' +
         'GetFileAttributesW|MoveFileExW|FindFirstFileW|FILETIME|SYSTEMTIME|gmtime_s|_wtof|_wcsicmp|wmain|Sleep|INVALID_HANDLE_VALUE|GetLastError|' +
         'WaitForSingleObject|CloseHandle|InetPtonA|MultiByteToWideChar|WideCharToMultiByte|GetCurrentProcessId|fwprintf|HKEY\w*|WinHttp\w+|' +
         'BCrypt\w+|CryptProtectData)\b|(^|[^A-Za-z0-9_])L"|\.exe"'   # M5a: a Windows file name in a literal too
$named = @(foreach ($f in $core) { Select-String -Path (Join-Path $PSScriptRoot $f) -Pattern $winre -CaseSensitive })
if ($named.Count) { foreach ($m in $named) { "the core names Windows (program-spec 51, OS-I1): $($m.Filename):$($m.LineNumber): $($m.Line.Trim())" }; exit 3 }
"the core names no Windows header or call ($($core.Count) files)"
$vs =& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$dump = cmd /c "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul 2>&1 && set"
foreach ($l in $dump) { if ($l -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2]) } }
$H = $PSScriptRoot; $O = Join-Path $H "out"; New-Item -ItemType Directory -Force $O | Out-Null
$exe = Join-Path $O "dn-engine-$Name.exe"
# the recovery words' list (section 30): BIP 39's English, its SHA-256 pinned; made into a header the engine compiles in
$list = Join-Path $H "data\bip39-english.txt"
$sha = (Get-FileHash -Algorithm SHA256 $list).Hash.ToLower()
if ($sha -ne "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda") { "the word list is not BIP 39's English ($sha)"; exit 2 }
$words = Get-Content -Encoding ASCII $list
if ($words.Count -ne 2048) { "the word list has $($words.Count) words, not 2048"; exit 2 }
$hdr = "// Made by build-msvc.ps1 from data\bip39-english.txt (BIP 39's English list, MIT). Do not edit.`n#pragma once`nstatic const char* const BIP39[2048] = {`n" + (($words | ForEach-Object { "`"$_`"" }) -join ",`n") + "`n};`n"
[IO.File]::WriteAllText((Join-Path $O "bip39_words.h"), $hdr)
Push-Location $O
cl /nologo /c /O2 /MT /D_CRT_SECURE_NO_WARNINGS "$H\..\crypto\monocypher\monocypher.c" /Fo:"$O\monocypher.obj" | Out-Null
cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS /I "$O" "$H\dn_engine.cpp" "$O\monocypher.obj" /Fe:$exe /link /SUBSYSTEM:CONSOLE
$code = $LASTEXITCODE
Pop-Location
"build exit $code"
if ($code -ne 0) { exit $code }
"built $exe"
# the tests' key checker (section 29, ID1): the network's own loader, tools\mt-block\mt-id.h, read as it is; with the
# network's own manifest (tools\mt-link\utf8.manifest, their G.35): the UTF-8 code page, so it opens a path in any script
$M = "/MANIFEST:EMBED", "/MANIFESTINPUT:$H\..\mt-link\utf8.manifest", "/MANIFESTUAC:NO"
$K = Join-Path $O "keycheck"; New-Item -ItemType Directory -Force $K | Out-Null
Push-Location $K
cl /nologo /O2 /MT /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS "$H\test\keycheck.cpp" "$H\..\crypto\monocypher\monocypher.c" /Fe:"$O\keycheck.exe" /link $M | Out-Null
$kc = $LASTEXITCODE
Pop-Location
if ($kc -ne 0) { "keycheck: build exit $kc"; exit $kc }
"built $O\keycheck.exe"
# the tests' owner checker (section 30, ID9): the network's own mt-card.h, read as it is
Push-Location $K
cl /nologo /O2 /MT /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS "$H\test\ownercheck.cpp" "$O\monocypher.obj" /Fe:"$O\ownercheck.exe" /link $M | Out-Null
$oc = $LASTEXITCODE
Pop-Location
if ($oc -ne 0) { "ownercheck: build exit $oc"; exit $oc }
"built $O\ownercheck.exe"
# the tests' history writer (section 34): the engine's own store code (history.h), the network's key loader
Push-Location $K
$hout = cl /nologo /O2 /MT /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS "$H\test\histcheck.cpp" "$O\monocypher.obj" /Fe:"$O\histcheck.exe" /link $M
$hc = $LASTEXITCODE
Pop-Location
if ($hc -ne 0) { $hout | Select-Object -Last 12; "histcheck: build exit $hc"; exit $hc }
"built $O\histcheck.exe"
# tufclient.exe: the engine's own TUF client (tuf.h) on the command line, for test_update.py and the TUF conformance suite (42)
$tout = cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /D_CRT_SECURE_NO_WARNINGS "$H\test\tufclient.cpp" "$O\monocypher.obj" /Fo:"$O\\" /Fe:"$O\tufclient.exe" /link $M
$tc = $LASTEXITCODE
if ($tc -ne 0) { $tout | Select-Object -Last 20; "tufclient: build exit $tc"; exit $tc }
"built $O\tufclient.exe"
# faketime.exe: the conformance suite's "faketime <time> <command>" on Windows, for tufclient only (42.8, UP17)
$fout = cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS "$H\test\faketime.cpp" /Fo:"$O\\" /Fe:"$O\faketime.exe"
$fc = $LASTEXITCODE
if ($fc -ne 0) { $fout | Select-Object -Last 20; "faketime: build exit $fc"; exit $fc }
"built $O\faketime.exe"
# dnfetch.exe: the engine's own downloader (fetch.h) on the reference's command line, for test_fetch_cpp.py (45)
$dout = cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS "$H\test\dnfetch.cpp" /Fo:"$O\\" /Fe:"$O\dnfetch.exe"
$dc = $LASTEXITCODE
if ($dc -ne 0) { $dout | Select-Object -Last 20; "dnfetch: build exit $dc"; exit $dc }
"built $O\dnfetch.exe"
# oscheck.exe: os.h's calls on their own (program-spec 51: the seam's proof on each system; test_os_linux.sh builds it on Linux)
$xout = cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /D_CRT_SECURE_NO_WARNINGS "$H\test\oscheck.cpp" "$O\monocypher.obj" /Fo:"$O\\" /Fe:"$O\oscheck.exe"
$xc = $LASTEXITCODE
if ($xc -ne 0) { $xout | Select-Object -Last 20; "oscheck: build exit $xc"; exit $xc }
"built $O\oscheck.exe"
