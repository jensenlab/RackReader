# One-time setup on the lab Windows PC: installs RackReader and makes it start by itself at logon.
# Run from the RackReader folder in PowerShell:  powershell -ExecutionPolicy Bypass -File install\install-windows.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = (Get-Command py -ErrorAction SilentlyContinue)
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { throw "Python 3.10+ is required: install it from python.org (tick 'Add to PATH'), then run this again." }

if (-not (Test-Path "$root\frontend\dist\index.html")) {
    Write-Host "Note: frontend\dist is missing, so the service will only answer API calls. Use the RackReader.zip release (it includes the web app)."
}
$ver = & $py.Source -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ([version]$ver -lt [version]"3.10") { throw "Python $ver found; 3.10 or newer is required." }

Write-Host "Setting up Python packages (a minute or two the first time)..."
& $py.Source -m venv "$root\.venv"
& "$root\.venv\Scripts\python.exe" -m pip install -q -r "$root\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw "Installing the Python packages failed (see the messages above)." }
$data = Join-Path $env:USERPROFILE "RackReaderData"
New-Item -ItemType Directory -Force $data | Out-Null

# the barcode reader needs a native library that ships inside the pylibdmtx package but depends on the Visual C++ runtime
& "$root\.venv\Scripts\python.exe" -c "from pylibdmtx import pylibdmtx" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "The barcode library did not load. Install the 'Microsoft Visual C++ Redistributable (x64)' from https://aka.ms/vs/17/release/vc_redist.x64.exe, then run this again."
}

$pyw = "$root\.venv\Scripts\pythonw.exe"
$action = New-ScheduledTaskAction -Execute $pyw -Argument "-m rackreader" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBattery
Stop-ScheduledTask -TaskName RackReader -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName RackReader -Confirm:$false -ErrorAction SilentlyContinue

Register-ScheduledTask -TaskName RackReader -Action $action -Trigger $trigger -Settings $settings | Out-Null
Start-ScheduledTask -TaskName RackReader

Write-Host "Starting..."
$up = $false
foreach ($i in 1..20) {
    Start-Sleep -Seconds 1
    try { Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/config" -TimeoutSec 5 | Out-Null; $up = $true; break } catch { }
}
if ($up) {
    Write-Host "RackReader is running and will start at every logon."
    Write-Host "Open https://jensenlab.github.io/RackReader/  (or http://127.0.0.1:8000)"
} else {
    Write-Host "The service did not answer within 20 seconds. Look at $data\service.log, or run it by hand to see the error:"
    Write-Host "  $root\.venv\Scripts\python.exe -m rackreader"
    exit 1
}
