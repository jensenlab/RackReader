# Windows scanner helper (WIA, built into Windows; nothing to install). Prints one JSON event per line, like macos_scan.swift.
#   windows_scan.ps1 probe
#   windows_scan.ps1 scan -Dpi 300 -Out C:\path\scan.png [-Area x,y,w,h]   (inches)
param([string]$Action = "probe", [int]$Dpi = 300, [string]$Out = "", [string]$Area = "")
$ErrorActionPreference = "Stop"
function Emit($o) { [Console]::Out.WriteLine(($o | ConvertTo-Json -Compress)) }
function Fail($kind, $msg, $code) { Emit @{ event = "error"; kind = $kind; message = $msg }; exit $code }

try {
    $mgr = New-Object -ComObject WIA.DeviceManager
    $info = $null
    foreach ($i in $mgr.DeviceInfos) { if ($i.Type -eq 1) { $info = $i; break } }   # 1 = scanner
    if (-not $info) { Fail "none" "No scanner found. Check that it is plugged in and switched on." 5 }
    $name = [string]$info.Properties.Item("Name").Value
    if ($Action -eq "probe") { Emit @{ event = "ready"; name = $name }; exit 0 }

    Emit @{ event = "found"; name = $name }
    $dev = $info.Connect()
    try { $dev.Properties.Item("Document Handling Select").Value = 1 } catch { }   # flatbed, where the driver has the property
    $item = $dev.Items.Item(1)
    function SetProp($n, $v) { try { $item.Properties.Item($n).Value = [int]$v } catch { } }
    SetProp "Current Intent" 2            # grayscale
    SetProp "Horizontal Resolution" $Dpi
    SetProp "Vertical Resolution" $Dpi
    if ($Area) {
        $a = $Area.Split(",") | ForEach-Object { [double]$_ }
        SetProp "Horizontal Start Position" ($a[0] * $Dpi)
        SetProp "Vertical Start Position" ($a[1] * $Dpi)
        SetProp "Horizontal Extent" ($a[2] * $Dpi)
        SetProp "Vertical Extent" ($a[3] * $Dpi)
    }
    Emit @{ event = "scanning" }
    try { $img = $item.Transfer("{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}") }   # PNG
    catch { $img = $item.Transfer() }                                          # a driver that cannot make PNG: take its own format
    if ($img.FileExtension -and ("." + $img.FileExtension) -ne [IO.Path]::GetExtension($Out)) { $Out = [IO.Path]::ChangeExtension($Out, $img.FileExtension) }
    if (Test-Path $Out) { Remove-Item $Out -Force }
    $img.SaveFile($Out)
    Emit @{ event = "saved"; path = $Out }
    exit 0
} catch {
    $m = $_.Exception.Message
    $hr = $_.Exception.HResult
    if ($hr -eq -2145320954 -or $m -match "busy") { Fail "busy" "The scanner is busy: close any other scanning program." 4 }
    if ($hr -eq -2145320955 -or $m -match "offline") { Fail "none" "The scanner is offline or switched off." 5 }
    Fail "failed" $m 6
}
