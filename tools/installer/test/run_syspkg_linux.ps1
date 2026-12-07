# The Linux system packages' suite in WSL's test distributions, in its order (docs/program-spec.md 99.8 and 100.2;
# rounds P99 and P99b): the stage built once on Ubuntu, then each distribution's cases as the user, then as root, every
# step by run_syspkg_linux.sh. The cases hand their packages and repositories on through WORK (/mnt/wsl, which every
# distribution sees); WORK is removed at the end (as root: the root cases' files are root's). Run it under the lab's
# CPU lock (the caller takes it). One line a step, then the totals; exit 0 only when every case passed. -Cases names the
# cases to run (a round's changed part, decision 216; commas or spaces): each step keeps only those, in its own order, and
# a step left with none is not run (the build always is); none named: the whole list.
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\installer\test\run_syspkg_linux.ps1 -Out C:\...\DIR [-Cases SY1,SY3]
param([Parameter(Mandatory = $true)][string]$Out, [string]$Work = '/mnt/wsl/dn-syspkg',
      [string]$User = 'dn', [string]$Ubuntu = 'Ubuntu-24.04', [string]$Fedora = 'FedoraLinux-45', [string]$Arch = 'archlinux',
      [string[]]$Cases = @())
$Cases = @($Cases | ForEach-Object { $_ -split '[,\s]+' } | Where-Object { $_ } | ForEach-Object { $_.ToUpper() })
$env:WSL_UTF8 = '1'
if ($Work -notmatch '^/mnt/wsl/[A-Za-z0-9._-]+$') { "WORK is a folder of its own under /mnt/wsl, not $Work"; exit 2 }
New-Item -ItemType Directory -Force $Out | Out-Null
$sh = (wsl.exe -d $Ubuntu -u $User -- wslpath -a -u ((Join-Path $PSScriptRoot 'run_syspkg_linux.sh') -replace '\\', '/')) | Select-Object -First 1   # this folder's script, as WSL sees it
$o = (wsl.exe -d $Ubuntu -u $User -- wslpath -a -u ($Out -replace '\\', '/')) | Select-Object -First 1
if (-not $o) { "the output folder has no WSL path: $Out"; exit 2 }
foreach ($d in @($Ubuntu, $Fedora, $Arch)) { wsl.exe -d $d -u root -- rm -rf $Work }
$steps = @(
    @($Ubuntu, $User, 'build'),
    @($Ubuntu, $User, 'cases', 'SY1', 'SY3', 'SY17', 'LB2', 'SB6', 'SB7'),
    @($Fedora, $User, 'cases', 'SY2', 'SY4', 'LB2', 'SY14', 'SY19', 'SB8'),
    @($Arch, $User, 'cases', 'LB2', 'SY14', 'SY19'),
    @($Ubuntu, 'root', 'cases', 'SY5', 'SY21', 'SY6', 'SY7', 'SY20', 'SY8', 'SY9', 'SY18', 'LB3'),   # SY21 after SY5, SY20 after SY7 (128.10)
    @($Fedora, 'root', 'cases', 'SY10', 'SY11', 'SY12', 'SY22', 'SY13'))   # SY22 after SY12 (131.3)
$built = $true
$want = 0
foreach ($s in $steps) {
    $args2 = @($s[2..($s.Count - 1)])
    if ($s[2] -eq 'cases') {
        $names = @($args2[1..($args2.Count - 1)])
        if ($Cases.Count) { $names = @($names | Where-Object { $Cases -contains $_ }) }
        if (-not $names.Count) { continue }
        $want += $names.Count
        $args2 = @('cases') + $names
    }
    if (-not $built) { "not run (no stage): $($s[0]) $($s[1]) $($args2 -join ' ')"; continue }
    $line = (wsl.exe -d $s[0] -u $s[1] -- bash $sh $Work $o @args2) -join ' '
    "$(Get-Date -Format HH:mm:ss) $($s[0]) $($s[1]): $line"
    if ($s[2] -eq 'build' -and $LASTEXITCODE -ne 0) { $built = $false }
}
foreach ($d in @($Ubuntu, $Fedora, $Arch)) { wsl.exe -d $d -u root -- rm -rf $Work }
$pass = 0; $fail = 0
foreach ($f in Get-ChildItem $Out -Filter '*-*.txt' | Where-Object { $_.Name -ne 'build.txt' }) {
    $l = Get-Content $f.FullName
    $pass += ($l | Where-Object { $_ -match '^(SY|LB|SB)\d+ PASS' }).Count
    $fail += ($l | Where-Object { $_ -match '^(SY|LB|SB)\d+ FAIL' }).Count
}
"WORK removed; $pass PASS, $fail FAIL of $want cases"
if ($built -and $pass -eq $want -and $fail -eq 0) { exit 0 } else { exit 1 }
