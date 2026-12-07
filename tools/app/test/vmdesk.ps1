# The lab's real desktop (round P103c, program-spec 104): a Hyper-V machine's screen read and a person's input given,
# through Hyper-V's own calls (root\virtualization\v2), from the PC; nothing is installed in the machine for it. Run as
# a member of "Hyper-V Administrators" (experiments\p103-hyperv-on.bat). One verb a call:
#   vmdesk.ps1 shot OUT.png [W H]        the screen as Hyper-V's thumbnail of W x H (the screen's own size: no scaling)
#   vmdesk.ps1 text "ASCII"              typed a key at a time on a US layout (Msvm_Keyboard.TypeKey, Shift held for
#                                        capitals and the shifted signs). Not TypeText: GNOME's Wayland session takes
#                                        none of its characters (P103d's RS2, 5 Dec; the text console did)
#   vmdesk.ps1 secret                    the same for the text in $env:DN_VM_TEXT (a password: never on a command line,
#                                        never printed). Its own verb, not "text -": Windows PowerShell 5.1 ends a -File
#                                        run with code 2 and no word at all when an argument is a lone "-" (P103c's RD2,
#                                        5 Dec)
#   vmdesk.ps1 key NAME[+NAME...]        a chord by Windows' virtual-key names: super, ctrl, alt, shift, enter, esc,
#                                        tab, f10, up, down, left, right, a-z, 0-9 (held in order, let go in reverse)
#   vmdesk.ps1 move X Y                  the pointer to X,Y of the screen (Msvm_SyntheticMouse.SetAbsolutePosition)
#   vmdesk.ps1 click X Y [left|right|middle] [N]
#   vmdesk.ps1 drag X Y X2 Y2 [STEPS]    the left button held from X,Y to X2,Y2 in STEPS moves
# Prints one line ("ok ..." or "no ..."); exit 0 or 1. The machine's name: $env:DN_VM, else dn-gnome.
param([Parameter(Mandatory = $true)][string]$Verb, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)
$ErrorActionPreference = 'Stop'
$ns = 'root\virtualization\v2'
$name = if ($env:DN_VM) { $env:DN_VM } else { 'dn-gnome' }
$vm = Get-CimInstance -Namespace $ns -ClassName Msvm_ComputerSystem -Filter "ElementName='$name'"
if (-not $vm) { "no machine $name"; exit 1 }
function Get-Dev([string]$cls) { $d = Get-CimAssociatedInstance -InputObject $vm -ResultClassName $cls; if (-not $d) { "no $cls"; exit 1 }; $d }
function Test-Ok($r, [string]$what) { if ($r.ReturnValue -ne 0) { "no: $what returned $($r.ReturnValue)"; exit 1 } }
$vk = @{ super = 0x5B; ctrl = 0x11; alt = 0x12; shift = 0x10; enter = 0x0D; esc = 0x1B; tab = 0x09; space = 0x20;
         back = 0x08; del = 0x2E; f10 = 0x79; up = 0x26; down = 0x28; left = 0x25; right = 0x27; home = 0x24; end = 0x23 }
function Get-Vk([string]$k) {
    $k = $k.ToLower()
    if ($vk.ContainsKey($k)) { return $vk[$k] }
    if ($k -match '^[a-z0-9]$') { return [int][char]$k.ToUpper() }
    "no key named $k"; exit 1
}
$fromEnv = $Verb -eq 'secret'
if ($fromEnv) { $Verb = 'text' }
switch ($Verb) {
    'shot' {
        $out = $Rest[0]; $w = if ($Rest.Count -ge 3) { [int]$Rest[1] } else { 1280 }; $h = if ($Rest.Count -ge 3) { [int]$Rest[2] } else { 800 }
        $sd = Get-CimAssociatedInstance -InputObject $vm -ResultClassName Msvm_VirtualSystemSettingData | Where-Object { $_.VirtualSystemType -eq 'Microsoft:Hyper-V:System:Realized' }
        $svc = Get-CimInstance -Namespace $ns -ClassName Msvm_VirtualSystemManagementService
        $r = Invoke-CimMethod -InputObject $svc -MethodName GetVirtualSystemThumbnailImage -Arguments @{ TargetSystem = $sd; WidthPixels = [uint16]$w; HeightPixels = [uint16]$h }
        Test-Ok $r 'GetVirtualSystemThumbnailImage'
        $data = [byte[]]$r.ImageData
        if ($data.Length -lt $w * $h * 2) { "no: a picture of $($data.Length) bytes"; exit 1 }
        Add-Type -AssemblyName System.Drawing
        $bmp = New-Object System.Drawing.Bitmap($w, $h, [System.Drawing.Imaging.PixelFormat]::Format16bppRgb565)
        $bd = $bmp.LockBits((New-Object System.Drawing.Rectangle(0, 0, $w, $h)), [System.Drawing.Imaging.ImageLockMode]::WriteOnly, $bmp.PixelFormat)
        for ($y = 0; $y -lt $h; $y++) { [System.Runtime.InteropServices.Marshal]::Copy($data, $y * $w * 2, [IntPtr]($bd.Scan0.ToInt64() + $y * $bd.Stride), $w * 2) }
        $bmp.UnlockBits($bd); $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
        "ok $out"
    }
    'text' {
        $t = if ($fromEnv) { $env:DN_VM_TEXT } else { $Rest -join ' ' }   # secret: never on a command line
        if (-not $t) { "no text to type"; exit 1 }
        $kb = Get-Dev 'Msvm_Keyboard'
        # a US layout: each sign's key, and the shifted sign on the same key
        $plain = @{ ' ' = 0x20; '-' = 0xBD; '=' = 0xBB; '[' = 0xDB; ']' = 0xDD; '\' = 0xDC; ';' = 0xBA; "'" = 0xDE; ',' = 0xBC; '.' = 0xBE; '/' = 0xBF; '`' = 0xC0 }
        $shifted = @{ '!' = 0x31; '@' = 0x32; '#' = 0x33; '$' = 0x34; '%' = 0x35; '^' = 0x36; '&' = 0x37; '*' = 0x38; '(' = 0x39; ')' = 0x30;
                      '_' = 0xBD; '+' = 0xBB; '{' = 0xDB; '}' = 0xDD; '|' = 0xDC; ':' = 0xBA; '"' = 0xDE; '<' = 0xBC; '>' = 0xBE; '?' = 0xBF; '~' = 0xC0 }
        $i = 0
        foreach ($ch in $t.ToCharArray()) {
            $i++; $c = [string]$ch; $code = 0; $sh = $false
            if ($c -cmatch '^[a-z]$') { $code = [int][char]$c.ToUpper() }
            elseif ($c -cmatch '^[A-Z]$') { $code = [int][char]$c; $sh = $true }
            elseif ($c -match '^[0-9]$') { $code = [int][char]$c }
            elseif ($plain.ContainsKey($c)) { $code = $plain[$c] }
            elseif ($shifted.ContainsKey($c)) { $code = $shifted[$c]; $sh = $true }
            else { $t = $null; "no key for the character at $i"; exit 1 }   # never the character itself (a password's)
            if ($sh) { Test-Ok (Invoke-CimMethod -InputObject $kb -MethodName PressKey -Arguments @{ KeyCode = 0x10 }) 'PressKey' }
            Test-Ok (Invoke-CimMethod -InputObject $kb -MethodName TypeKey -Arguments @{ KeyCode = [int]$code }) 'TypeKey'
            if ($sh) { Test-Ok (Invoke-CimMethod -InputObject $kb -MethodName ReleaseKey -Arguments @{ KeyCode = 0x10 }) 'ReleaseKey' }
        }
        $t = $null
        "ok typed $i keys"
    }
    'key' {
        $kb = Get-Dev 'Msvm_Keyboard'
        $keys = @($Rest[0] -split '\+' | ForEach-Object { Get-Vk $_ })
        if ($keys.Count -eq 1) { Test-Ok (Invoke-CimMethod -InputObject $kb -MethodName TypeKey -Arguments @{ KeyCode = [int]$keys[0] }) 'TypeKey' }
        else {
            foreach ($k in $keys[0..($keys.Count - 2)]) { Test-Ok (Invoke-CimMethod -InputObject $kb -MethodName PressKey -Arguments @{ KeyCode = [int]$k }) 'PressKey' }
            Test-Ok (Invoke-CimMethod -InputObject $kb -MethodName TypeKey -Arguments @{ KeyCode = [int]$keys[-1] }) 'TypeKey'
            for ($i = $keys.Count - 2; $i -ge 0; $i--) { Test-Ok (Invoke-CimMethod -InputObject $kb -MethodName ReleaseKey -Arguments @{ KeyCode = [int]$keys[$i] }) 'ReleaseKey' }
        }
        "ok key $($Rest[0])"
    }
    'move' {
        $r = Invoke-CimMethod -InputObject (Get-Dev 'Msvm_SyntheticMouse') -MethodName SetAbsolutePosition -Arguments @{ HorizontalPosition = [int]$Rest[0]; VerticalPosition = [int]$Rest[1] }
        Test-Ok $r 'SetAbsolutePosition'; "ok at $($Rest[0]),$($Rest[1])"
    }
    'click' {
        $m = Get-Dev 'Msvm_SyntheticMouse'
        $b = switch ($(if ($Rest.Count -ge 3) { $Rest[2] } else { 'left' })) { 'left' { 1 } 'right' { 2 } 'middle' { 3 } default { "no button $_"; exit 1 } }
        $n = if ($Rest.Count -ge 4) { [int]$Rest[3] } else { 1 }
        Test-Ok (Invoke-CimMethod -InputObject $m -MethodName SetAbsolutePosition -Arguments @{ HorizontalPosition = [int]$Rest[0]; VerticalPosition = [int]$Rest[1] }) 'SetAbsolutePosition'
        Start-Sleep -Milliseconds 80
        for ($i = 0; $i -lt $n; $i++) { Test-Ok (Invoke-CimMethod -InputObject $m -MethodName ClickButton -Arguments @{ ButtonIndex = [int]$b }) 'ClickButton' }
        "ok clicked $($Rest[0]),$($Rest[1])"
    }
    'drag' {
        $m = Get-Dev 'Msvm_SyntheticMouse'
        $x = [int]$Rest[0]; $y = [int]$Rest[1]; $x2 = [int]$Rest[2]; $y2 = [int]$Rest[3]; $steps = if ($Rest.Count -ge 5) { [int]$Rest[4] } else { 12 }
        Test-Ok (Invoke-CimMethod -InputObject $m -MethodName SetAbsolutePosition -Arguments @{ HorizontalPosition = $x; VerticalPosition = $y }) 'SetAbsolutePosition'
        Start-Sleep -Milliseconds 80
        Test-Ok (Invoke-CimMethod -InputObject $m -MethodName SetButtonState -Arguments @{ ButtonIndex = 1; IsDown = $true }) 'SetButtonState'
        for ($i = 1; $i -le $steps; $i++) {
            Start-Sleep -Milliseconds 40
            $px = [int]($x + ($x2 - $x) * $i / $steps); $py = [int]($y + ($y2 - $y) * $i / $steps)
            Test-Ok (Invoke-CimMethod -InputObject $m -MethodName SetAbsolutePosition -Arguments @{ HorizontalPosition = $px; VerticalPosition = $py }) 'SetAbsolutePosition'
        }
        Start-Sleep -Milliseconds 80
        Test-Ok (Invoke-CimMethod -InputObject $m -MethodName SetButtonState -Arguments @{ ButtonIndex = 1; IsDown = $false }) 'SetButtonState'
        "ok dragged $x,$y to $x2,$y2"
    }
    default { "no verb $Verb"; exit 1 }
}
