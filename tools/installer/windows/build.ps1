# Builds DeepNile's MSI on Windows (docs/program-spec.md 36) with Windows' own msi.dll and cabinet.dll: msibuild.exe,
# then the stage (the program as it is installed), then the package. Nothing is downloaded.
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\installer\windows\build.ps1 [-Test] [-Version X.Y.Z]
# -Test builds "DeepNile Test": its own upgrade code, folder, sign-in entry and list entry, for the suite only, so a
# test never touches a real installation.
# The network's programs (program-spec 89, round P78; the network's E.14 (i)): ... -Set <Name> -Node <mt-node.exe> [-Commit X]
# carries the CPU set tools\release\out\mt-block-<Name> (a value with \ or / is the folder itself), the commit's
# profile.json and that mt-node, after the release lane's own check of the set (repro-check.ps1 -CheckSet); without
# -Set the MSI is the lab's as before. -CheckWith and -Repo are the suite's (89.5), with -Test only.
# The release's signed metadata (program-spec 97.2, round P89): ... -Metadata DIR carries DIR's root.json, timestamp.json,
# snapshot.json and targets.json (version N, made before the MSI) beside the engine, byte for byte and read only: the
# engine's first trust (42.1). Each must be a JSON object whose signed._type is its role, and targets.json must name no
# .msi target (N never names the MSI); their signatures are the engine's to verify. With them goes the root chain
# (97.2's "The root chain in the package"): 2.root.json ... n.root.json, n being root.json's own signed.version, each a
# root of its version and n.root.json root.json's bytes; DIR holds exactly these files. Without -Metadata nothing
# changes, except that a set's FILES.txt may never name one of these names (a set never plants a first trust).
param([switch]$Test, [string]$Version = "", [string]$Shell = "p59", [string]$Engine = "p32",
      [string]$Set = "", [string]$Node = "", [string]$Commit = "HEAD", [string]$CheckWith = "", [string]$Repo = "",
      [string]$Metadata = "")
$ErrorActionPreference = 'Stop'
$H = $PSScriptRoot; $R = (Resolve-Path "$H\..\..\..").Path; $O = Join-Path $H "out"
New-Item -ItemType Directory -Force $O | Out-Null
if (-not $Version) { $Version = (Get-Content "$H\VERSION" -Raw).Trim() }
# the two products: their upgrade codes never change (an MSI's family)
if ($Test) { $Name = "DeepNile Test"; $Upgrade = "{EF9A649F-BC33-4A17-9E37-2879E5678F88}"; $Key = "DeepNileTest" }
else { $Name = "DeepNile"; $Upgrade = "{6513CEC6-C812-48A9-ABF8-A9AD60A09333}"; $Key = "DeepNile" }

# ---- program-spec 89.2, steps 1 to 3: before anything is built; each stop says why and writes no MSI
function Stop-Build([string]$step, [string]$why, [string]$sec = "89.2") {
    $u = $env:USERPROFILE; if ($u) { $why = $why.Replace($u, 'C:\Users\<user>') }
    $t = Join-Path $O "profile-$Key.json"; if (Test-Path -LiteralPath $t) { Remove-Item -LiteralPath $t }   # the build's own copy
    "STOP (program-spec $sec $step): $why; no MSI"; exit 1
}
function Get-Sha([string]$f) { (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLowerInvariant() }

# ---- program-spec 97.2 (round P89): -Metadata's files (the four and the root chain), checked before anything is built;
# each stop writes no MSI
$MetaNames = @("root.json", "timestamp.json", "snapshot.json", "targets.json")
$meta = $null
if ($Metadata) {
    if (-not (Test-Path -LiteralPath $Metadata -PathType Container)) { Stop-Build "-Metadata" "no folder $Metadata" "97.2" }
    $MD = (Resolve-Path -LiteralPath $Metadata).Path
    Add-Type -AssemblyName System.Web.Extensions   # its parser keeps names' case, unlike ConvertFrom-Json's objects
    $Obj = [System.Collections.Generic.Dictionary[string, object]]
    $meta = @()
    foreach ($n in $MetaNames) {   # all four first: a missing one stops before any is judged
        if (-not (Test-Path -LiteralPath (Join-Path $MD $n) -PathType Leaf)) { Stop-Build "-Metadata" "the folder has no $n (root.json, timestamp.json, snapshot.json and targets.json come together)" "97.2" }
    }
    foreach ($n in $MetaNames) {
        $role = $n.Substring(0, $n.Length - 5)
        # read once: the bytes judged are the bytes shipped
        $bytes = [IO.File]::ReadAllBytes((Join-Path $MD $n))
        $doc = $null
        try {
            $js = New-Object System.Web.Script.Serialization.JavaScriptSerializer
            $js.MaxJsonLength = [int]::MaxValue
            $doc = $js.DeserializeObject((New-Object Text.UTF8Encoding($false, $true)).GetString($bytes))
        } catch { Stop-Build "-Metadata" "$n is not JSON" "97.2" }
        $signed = if ($doc -is $Obj -and $doc.ContainsKey('signed')) { $doc['signed'] } else { $null }
        $type = if ($signed -is $Obj -and $signed.ContainsKey('_type')) { $signed['_type'] } else { $null }
        if (-not ($doc -is $Obj)) { Stop-Build "-Metadata" "$n is not a JSON object" "97.2" }
        if (-not ($type -is [string]) -or $type -cne $role) { Stop-Build "-Metadata" "$n's signed._type is $(if ($type -is [string]) { "'$type'" } else { 'missing' }), not '$role'" "97.2" }
        if ($role -eq 'targets') {
            $tg = if ($signed.ContainsKey('targets')) { $signed['targets'] } else { $null }
            if (-not ($tg -is $Obj)) { Stop-Build "-Metadata" "targets.json's signed.targets is not an object" "97.2" }
            $m = @($tg.Keys | Where-Object { $_.ToLowerInvariant().EndsWith('.msi') })
            if ($m.Count) { Stop-Build "-Metadata" "targets.json names the MSI target $($m[0]): the shipped targets are N's, which never name the MSI (97.2 step 1)" "97.2" }
        }
        $meta += , @{ name = $n; bytes = $bytes; doc = $signed }
    }
    "-Metadata: root.json, timestamp.json, snapshot.json and targets.json, each its role, no MSI target"
    # the root chain: 2.root.json ... n.root.json, n root.json's own version; a gap, another file, another version or an
    # n.root.json other than root.json's bytes stops the build
    $rv = $meta[0].doc['version']
    if (-not ($rv -is [int] -or $rv -is [long]) -or $rv -lt 1) { Stop-Build "-Metadata" "root.json's signed.version is $(if ($null -eq $rv) { 'missing' } else { "'$rv'" }), not a whole number from 1" "97.2" }
    $want = @{}; foreach ($n in $MetaNames) { $want[$n] = 1 }
    for ($v = 2; $v -le $rv; $v++) {   # the first gap stops: the loop never runs past the files there are
        $n = "$v.root.json"
        if (-not (Test-Path -LiteralPath (Join-Path $MD $n) -PathType Leaf)) { Stop-Build "-Metadata" "the folder has no $n (root.json is version $($rv): 2.root.json to $rv.root.json come with it)" "97.2" }
        $want[$n] = 1
    }
    foreach ($e in Get-ChildItem -LiteralPath $MD -Force) {
        if (-not $want.ContainsKey($e.Name.ToLowerInvariant())) { Stop-Build "-Metadata" "the folder holds $($e.Name), which is not root.json, timestamp.json, snapshot.json, targets.json or 2.root.json to $rv.root.json (root.json is version $rv)" "97.2" }
    }
    for ($v = 2; $v -le $rv; $v++) {
        $n = "$v.root.json"
        $bytes = [IO.File]::ReadAllBytes((Join-Path $MD $n))
        $doc = $null
        try {
            $js = New-Object System.Web.Script.Serialization.JavaScriptSerializer
            $js.MaxJsonLength = [int]::MaxValue
            $doc = $js.DeserializeObject((New-Object Text.UTF8Encoding($false, $true)).GetString($bytes))
        } catch { Stop-Build "-Metadata" "$n is not JSON" "97.2" }
        if (-not ($doc -is $Obj)) { Stop-Build "-Metadata" "$n is not a JSON object" "97.2" }
        $signed = if ($doc.ContainsKey('signed')) { $doc['signed'] } else { $null }
        $type = if ($signed -is $Obj -and $signed.ContainsKey('_type')) { $signed['_type'] } else { $null }
        $ver = if ($signed -is $Obj -and $signed.ContainsKey('version')) { $signed['version'] } else { $null }
        if (-not ($type -is [string]) -or $type -cne 'root') { Stop-Build "-Metadata" "$n's signed._type is $(if ($type -is [string]) { "'$type'" } else { 'missing' }), not 'root'" "97.2" }
        if (-not ($ver -is [int] -or $ver -is [long]) -or $ver -ne $v) { Stop-Build "-Metadata" "$n's signed.version is $(if ($null -eq $ver) { 'missing' } else { "'$ver'" }), not $v" "97.2" }
        if ($v -eq $rv -and [Convert]::ToBase64String($bytes) -cne [Convert]::ToBase64String($meta[0].bytes)) { Stop-Build "-Metadata" "$n is not root.json's bytes (root.json is version $rv)" "97.2" }
        $meta += , @{ name = $n; bytes = $bytes; doc = $signed }
    }
    $Ship = @($meta | ForEach-Object { $_.name })
    "-Metadata: the root chain $(if ($rv -gt 1) { "2.root.json to $rv.root.json" } else { 'none (root.json is version 1)' }), nothing else in the folder"
}

$net = $null
if ($Set -or $Node -or $CheckWith -or $Repo) {
    if (-not $Set -or -not $Node) { Stop-Build "89.1" "-Set and -Node come together" }
    if (($CheckWith -or $Repo) -and -not $Test) { Stop-Build "89.5" "-CheckWith and -Repo are the suite's, taken with -Test only (MS-I1)" }
    $G = if ($Repo) { $Repo } else { $R }
    $ErrorActionPreference = 'Continue'
    $sha = "$(& git -C $G -c gc.auto=0 rev-parse --verify --quiet "$Commit^{commit}" 2>$null)".Trim()
    $ErrorActionPreference = 'Stop'
    if ($sha -notmatch '^[0-9a-f]{40}$') { Stop-Build "89.1" "$Commit is not a commit" }
    $SD = if ($Set -match '[\\/]') { $Set } else { Join-Path $R "tools\release\out\mt-block-$Set" }
    if (-not (Test-Path -LiteralPath $SD -PathType Container)) { Stop-Build "step 1" "no set folder $SD" }
    $SD = (Resolve-Path -LiteralPath $SD).Path
    # step 1: the release lane's check of the set, the commit by its full name
    $check = if ($CheckWith) { $CheckWith } else { Join-Path $R "tools\release\repro-check.ps1" }
    $ErrorActionPreference = 'Continue'
    $cout = & powershell -NoProfile -ExecutionPolicy Bypass -File $check -CheckSet $SD -Commit $sha 2>&1 | ForEach-Object { "$_" }
    $ccode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($ccode -ne 0) { $cout | Select-Object -Last 8 | ForEach-Object { "  $_" }; Stop-Build "step 1" "the set's check (repro-check.ps1 -CheckSet) exited $ccode" }
    "step 1: the set's check passed ($sha)"
    # step 2: the commit's own profile.json, byte for byte (git's blob, never the working tree's)
    $pf = Join-Path $O "profile-$Key.json"
    $si = New-Object System.Diagnostics.ProcessStartInfo
    $si.FileName = 'git'; $si.Arguments = "-C `"$G`" -c gc.auto=0 cat-file blob ${sha}:tools/release/profile.json"
    $si.UseShellExecute = $false; $si.RedirectStandardOutput = $true; $si.RedirectStandardError = $true; $si.CreateNoWindow = $true
    $pr = [System.Diagnostics.Process]::Start($si); $er = $pr.StandardError.ReadToEndAsync()
    $fs = [IO.File]::Create($pf); try { $pr.StandardOutput.BaseStream.CopyTo($fs) } finally { $fs.Close() }
    $pr.WaitForExit(); $null = $er.Result
    if ($pr.ExitCode -ne 0) { Stop-Build "step 2" "the commit holds no tools/release/profile.json" }
    try { $prof = [IO.File]::ReadAllText($pf, (New-Object Text.UTF8Encoding $false)) | ConvertFrom-Json } catch { Stop-Build "step 2" "its profile.json is not JSON" }
    $wins = @($prof.children | ForEach-Object { if ($_.binary) { $_.binary.windows } else { "(none)" } } | Sort-Object -Unique)
    if (($wins -join ',') -ne 'mt-block.exe,mt-node.exe') { Stop-Build "step 2" "the profile's Windows binaries are $($wins -join ', '), not mt-node.exe and mt-block.exe" }
    if ("$($prof.release)" -ne $Version) { Stop-Build "step 2" "the profile's release $($prof.release) is not this MSI's $Version (the installed engine would refuse it: release-profile-spec 4.4 step 3)" }
    $nv = @($prof.children | Where-Object { $_.binary -and $_.binary.windows -eq 'mt-node.exe' } | ForEach-Object { "$($_.version)" } | Sort-Object -Unique)
    if ($nv.Count -ne 1 -or -not $nv[0]) { Stop-Build "step 2" "the profile names no one version of mt-node" }
    "step 2: the commit's profile.json (release $($prof.release), $($nv[0]))"
    # step 3: the mt-node to carry is the profile's version, by its own selftest
    if (-not (Test-Path -LiteralPath $Node -PathType Leaf)) { Stop-Build "step 3" "no file $Node" }
    $Node = (Resolve-Path -LiteralPath $Node).Path
    $nsha = Get-Sha $Node
    $nout = Join-Path $O "node-selftest-$Key.txt"
    $np = Start-Process -FilePath $Node -ArgumentList "--selftest" -NoNewWindow -PassThru -RedirectStandardOutput $nout -RedirectStandardError "$nout.err"
    $null = $np.Handle   # Windows PowerShell keeps the exit code only once the handle was read
    if (-not $np.WaitForExit(60000)) { try { $np.Kill() } catch {}; Stop-Build "step 3" "mt-node's selftest did not end in 60 s" }
    $first = "$(Get-Content -LiteralPath $nout -TotalCount 1)".Trim()
    Remove-Item -LiteralPath $nout, "$nout.err" -ErrorAction SilentlyContinue
    if ($np.ExitCode -ne 0) { Stop-Build "step 3" "mt-node's selftest exited $($np.ExitCode)" }
    # P157c (program-spec 89.2 step 3): since v9.8u (round 962) mt-node's one version string carries a note after its
    # version ("mt-node v9.8zj (round 993; ...)"), so the selftest's first line ends "(<version> (<note>))", and the old
    # EndsWith("(<version>)") stopped every build with -Set (P156: IN17, IN18, IN24). The version is the profile's when
    # the line ends "(<version>)" or "(<version> (...))", as the engine reads a child's version line (it begins with the
    # profile's) and measure_ask.py mt-block's ("<version> ("); case counts, as before
    if ($first -cnotmatch ('\(' + [regex]::Escape($nv[0]) + '( \(.*\))?\)$')) { Stop-Build "step 3" "mt-node says '$first', not the profile's $($nv[0])" }
    "step 3: $($nv[0])'s selftest passed"
    # step 4's list, read now: every line of FILES.txt not starting with #: a name, its size, its SHA-256, a note
    $FL = Join-Path $SD "FILES.txt"
    if (-not (Test-Path -LiteralPath $FL -PathType Leaf)) { Stop-Build "step 4" "the set has no FILES.txt" }
    $taken = @{}; foreach ($n in "dn-engine.exe", "dn-shell.exe", "release.txt", "ui", "licenses", "profile.json", "mt-node.exe") { $taken[$n] = 1 }
    $seen = @{}
    $files = @()
    foreach ($l in [IO.File]::ReadAllLines($FL)) {
        if (-not $l.Trim() -or $l.StartsWith('#')) { continue }
        $w = $l.Trim() -split '\s+'
        if ($w.Count -lt 3 -or $w[1] -notmatch '^\d+$' -or $w[2] -notmatch '^[0-9a-fA-F]{64}$') { Stop-Build "step 4" "a FILES.txt line is not 'name size SHA-256': $l" }
        $fn = $w[0]
        if ($fn -match '[\\/:]' -or $fn -eq '..' -or $fn -eq '.') { Stop-Build "step 4" "FILES.txt names $fn, a name with a folder in it" }
        $k = $fn.ToLowerInvariant()
        if ($taken.ContainsKey($k)) { Stop-Build "step 4" "FILES.txt names $fn, which the stage holds already (the program's own)" }
        # 97.2: the release's signed metadata comes only by -Metadata; a set never plants a first trust, with or without it
        if ($MetaNames -contains $k -or $k -match '^[0-9]+\.root\.json$') { Stop-Build "step 4" "FILES.txt names $fn, a name of the release's signed metadata (root.json, timestamp.json, snapshot.json, targets.json, <v>.root.json): a set never plants a first trust" }
        if ($seen.ContainsKey($k)) { Stop-Build "step 4" "FILES.txt names $fn twice" }
        $seen[$k] = 1
        $files += , @($fn, [int64]$w[1], $w[2].ToLowerInvariant())
    }
    if (-not $seen.ContainsKey('mt-block.exe')) { Stop-Build "step 4" "the set names no mt-block.exe" }
    $net = @{ files = $files; profile = $pf; node = $Node; nsha = $nsha }
}

$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$dump = cmd /c "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul 2>&1 && set"
foreach ($l in $dump) { if ($l -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2]) } }
$tool = Join-Path $O "msibuild.exe"
Push-Location $O
$cout = cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS "$H\msibuild.cpp" /Fe:$tool
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) { $cout | Select-Object -Last 12; "msibuild: build exit $code"; exit $code }

# the stage: the program's files as they are installed; the kit's sources, its gallery and the frame's test page stay out
$S = Join-Path $O "stage-$Key"
if (Test-Path $S) { Remove-Item -Recurse -Force $S }
New-Item -ItemType Directory -Force "$S\ui" | Out-Null
Copy-Item "$R\tools\app\shell\win\out\dn-shell-$Shell.exe" "$S\dn-shell.exe"
Copy-Item "$R\tools\engine\out\dn-engine-$Engine.exe" "$S\dn-engine.exe"
# the release this is, read by the engine for its problem reports (docs\problems-spec.md 3: "program")
[IO.File]::WriteAllText("$S\release.txt", $Version, (New-Object Text.UTF8Encoding $false))
foreach ($d in "main", "firstrun", "install", "tray") { Copy-Item -Recurse "$R\tools\app\ui\$d" "$S\ui\$d" }
New-Item -ItemType Directory -Force "$S\ui\shell", "$S\ui\kit" | Out-Null
foreach ($f in "bridge.js", "frame.js", "frame.css", "sheet.js", "sheet.css") { Copy-Item "$R\tools\app\ui\shell\$f" "$S\ui\shell\$f" }
foreach ($f in "kit.css", "kit.js", "tokens.css", "brand.js") { Copy-Item "$R\tools\app\ui\kit\$f" "$S\ui\kit\$f" }
Copy-Item -Recurse "$R\tools\app\ui\kit\fonts" "$S\ui\kit\fonts"
Copy-Item -Recurse "$R\tools\app\ui\vendor" "$S\ui\vendor"   # E.16 (h), P62: KaTeX (its licence and source note with it), the maths' (program-spec 58)
# the licence texts of what this package carries (round P145, E.14 (m)): the stage's licenses folder, from
# tools\installer\licenses through stage_licenses.py, which checks each text against its list first; with -Set the texts of
# what the network's programs are built on go in too. The one step of this build that needs Python (its standard library)
$ErrorActionPreference = 'Continue'
$lout = & python "$R\tools\installer\stage_licenses.py" --system windows $(if ($net) { "--with-set" }) --out "$S\licenses" 2>&1 | ForEach-Object { "$_" }
$lcode = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($lcode -ne 0) { $lout | Select-Object -Last 4 | ForEach-Object { "  $_" }; Stop-Build "the licences" "the licence texts were not staged (stage_licenses.py exited $lcode)" "145.3" }
"$($lout | Select-Object -Last 1)"
if ($net) {   # program-spec 89.2 step 4: into the stage's root (the engine's {bin}); nothing there is overwritten (MS-I5)
    foreach ($f in $net.files) {
        $src = Join-Path $SD $f[0]; $dst = Join-Path $S $f[0]
        if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { Stop-Build "step 4" "the set has no $($f[0])" }
        if (Test-Path -LiteralPath $dst) { Stop-Build "step 4" "the stage holds $($f[0]) already" }
        Copy-Item -LiteralPath $src $dst
        # (PowerShell's names ignore case: a one-letter name here once hid the script's own folder, P78)
        $len = (Get-Item -LiteralPath $dst).Length; $fileSha = Get-Sha $dst
        if ($len -ne $f[1] -or $fileSha -ne $f[2]) { Stop-Build "step 4" "$($f[0]) is $len bytes, SHA-256 $fileSha; its line says $($f[1]) bytes, $($f[2])" }
    }
    Copy-Item -LiteralPath $net.profile "$S\profile.json"
    Copy-Item -LiteralPath $net.node "$S\mt-node.exe"
    if ((Get-Sha "$S\mt-node.exe") -ne $net.nsha) { Stop-Build "step 4" "mt-node.exe changed between its selftest and its copy" }
    Remove-Item -LiteralPath $net.profile
    "step 4: the stage took $($net.files.Count) files of the set, profile.json and mt-node.exe"
}
if ($meta) {   # program-spec 97.2 step 2: beside the engine (the stage's root, its folder and component), the bytes judged above
    foreach ($m in $meta) {
        $dst = Join-Path $S $m.name
        if (Test-Path -LiteralPath $dst) { Stop-Build "-Metadata" "the stage holds $($m.name) already" "97.2" }
        [IO.File]::WriteAllBytes($dst, $m.bytes)
    }
    "-Metadata: the stage took $($Ship -join ', ') beside the engine"
}

$msi = Join-Path $O ("{0}-{1}.msi" -f ($Name -replace ' ', '-'), $Version)
# with -Metadata the package is made under a temporary name, the metadata's files marked read only, then given its name: a
# package whose marking failed is never left under the MSI's name
$made = if ($meta) { "$msi.part" } else { $msi }
& $tool --stage $S --out $made --name $Name --version $Version --upgrade $Upgrade --icon "$R\tools\app\shell\win\deepnile.ico" --programs-dir $Name --run-name $Key --arp-key $Key --url-scheme $(if ($Test) { "deepnile-test" } else { "deepnile" }) $(if ($Test) { "--test-shortcuts" })
if ($LASTEXITCODE -ne 0) { "the package was not made"; exit $LASTEXITCODE }
if ($meta) {
    # read only beside the engine (42.1, 97.2): the File table's read-only bit (1) on each of them, in the stage root's
    # component, msibuild's own attributes kept (16384, compressed). msibuild itself marks no file read only.
    $BF = [Reflection.BindingFlags]
    function Invoke-Msi($o, [string]$what, $how, $with) { $o.GetType().InvokeMember($what, $how, $null, $o, $with) }
    $marks = @(); $why = $null; $wi = $null; $db = $null
    try {
        $wi = New-Object -ComObject WindowsInstaller.Installer
        $db = Invoke-Msi $wi 'OpenDatabase' $BF::InvokeMethod @($made, 1)   # 1: transact
        $vw = Invoke-Msi $db 'OpenView' $BF::InvokeMethod @('SELECT `File`, `FileName`, `Attributes` FROM `File` WHERE `Component_` = ''C_INSTALLDIR''')
        $null = Invoke-Msi $vw 'Execute' $BF::InvokeMethod $null
        while ($true) {
            $rec = Invoke-Msi $vw 'Fetch' $BF::InvokeMethod $null
            if ($null -eq $rec) { break }
            $fk = Invoke-Msi $rec 'StringData' $BF::GetProperty @(1)
            $long = ((Invoke-Msi $rec 'StringData' $BF::GetProperty @(2)) -split '\|')[-1]
            $at = Invoke-Msi $rec 'IntegerData' $BF::GetProperty @(3)
            if ($Ship -contains $long) { $marks += , @($fk, ($at -bor 1)) }
            $null = [Runtime.InteropServices.Marshal]::ReleaseComObject($rec)
        }
        $null = Invoke-Msi $vw 'Close' $BF::InvokeMethod $null
        $null = [Runtime.InteropServices.Marshal]::ReleaseComObject($vw)
        if ($marks.Count -ne $Ship.Count) { $why = "the package lists $($marks.Count) of the $($Ship.Count) beside the engine" }
        else {
            foreach ($k in $marks) {
                $up = Invoke-Msi $db 'OpenView' $BF::InvokeMethod @('UPDATE `File` SET `Attributes` = ' + $k[1] + ' WHERE `File` = ''' + $k[0] + '''')
                $null = Invoke-Msi $up 'Execute' $BF::InvokeMethod $null
                $null = Invoke-Msi $up 'Close' $BF::InvokeMethod $null
                $null = [Runtime.InteropServices.Marshal]::ReleaseComObject($up)
            }
            $null = Invoke-Msi $db 'Commit' $BF::InvokeMethod $null
        }
    } catch { $e = $_.Exception; if ($e.InnerException) { $e = $e.InnerException }; $why = "Windows Installer said: $($e.Message)" }
    finally {
        if ($db) { $null = [Runtime.InteropServices.Marshal]::ReleaseComObject($db) }
        if ($wi) { $null = [Runtime.InteropServices.Marshal]::ReleaseComObject($wi) }
        [GC]::Collect(); [GC]::WaitForPendingFinalizers()
    }
    if ($why) { Remove-Item -LiteralPath $made -ErrorAction SilentlyContinue; Stop-Build "-Metadata" "the metadata's files could not be marked read only ($why)" "97.2" }
    Move-Item -LiteralPath $made $msi -Force
    "-Metadata: its $($Ship.Count) files marked read only in the package"
}

# DeepNile-Setup.exe: the frame, its pages and the MSI as one resource of a small program with no window of its own
$P = Join-Path $O "payload-$Key"
if (Test-Path $P) { Remove-Item -Recurse -Force $P }
New-Item -ItemType Directory -Force $P | Out-Null
Copy-Item "$S\dn-shell.exe" "$P\dn-shell.exe"
Copy-Item -Recurse "$S\ui" "$P\ui"
Copy-Item $msi (Join-Path $P (Split-Path $msi -Leaf))
$size = (Get-ChildItem -Recurse -File $S | Measure-Object -Property Length -Sum).Sum
$info = '{"msi":"' + (Split-Path $msi -Leaf) + '","upgrade":"' + $Upgrade + '","version":"' + $Version + '","name":"' + $Name + '","size":' + $size + '}'
[IO.File]::WriteAllText((Join-Path $P "setup.json"), $info, (New-Object Text.UTF8Encoding $false))
$bin = Join-Path $O "payload-$Key.bin"
$fs = [IO.File]::Create($bin); $bw = New-Object IO.BinaryWriter($fs)
$files = @(Get-ChildItem -Recurse -File $P)
$bw.Write([Text.Encoding]::ASCII.GetBytes("DNPK1")); $bw.Write([uint32]$files.Count)
foreach ($f in $files) {
    $rel = $f.FullName.Substring($P.Length + 1).Replace('\', '/')
    $nb = [Text.Encoding]::UTF8.GetBytes($rel)
    $bw.Write([uint16]$nb.Length); $bw.Write($nb); $bw.Write([uint64]$f.Length); $bw.Write([IO.File]::ReadAllBytes($f.FullName))
}
$bw.Close(); $fs.Close()
$rcf = Join-Path $O "setup-$Key.rc"
$ico = "$R\tools\app\shell\win\deepnile.ico".Replace('\', '\\')
[IO.File]::WriteAllText($rcf, "1 ICON `"$ico`"`r`n101 RCDATA `"$($bin.Replace('\', '\\'))`"`r`n", (New-Object Text.UTF8Encoding $false))
$exe = Join-Path $O ("{0}-Setup-{1}.exe" -f ($Name -replace ' ', '-'), $Version)
Push-Location $O
rc /nologo /fo "$O\setup-$Key.res" $rcf | Out-Null
$sout = cl /nologo /O2 /MT /EHsc /std:c++17 /W4 /utf-8 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS "$H\setup.cpp" "$O\setup-$Key.res" /Fe:$exe /link /SUBSYSTEM:WINDOWS /MANIFEST:EMBED "/MANIFESTINPUT:$R\tools\app\shell\win\dn_shell.manifest" /MANIFESTUAC:NO
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) { $sout | Select-Object -Last 12; "setup: build exit $code"; exit $code }
"built $exe ($([math]::Round((Get-Item $exe).Length / 1MB, 1)) MB)"
