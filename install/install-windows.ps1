# One-time setup on the lab Windows PC: installs RackReader and makes it start by itself at logon.
# Run from the RackReader folder in PowerShell:  powershell -ExecutionPolicy Bypass -File install\install-windows.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = (Get-Command py -ErrorAction SilentlyContinue)
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { throw "Python 3.10+ is required: install it from python.org (tick 'Add to PATH'), then run this again." }

& $py.Source -m venv "$root\.venv"
& "$root\.venv\Scripts\python.exe" -m pip install -q -r "$root\requirements.txt"
$data = Join-Path $env:USERPROFILE "RackReaderData"
New-Item -ItemType Directory -Force $data | Out-Null

$pyw = "$root\.venv\Scripts\pythonw.exe"
$action = New-ScheduledTaskAction -Execute $pyw -Argument "-m rackreader" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable
Unregister-ScheduledTask -TaskName RackReader -Confirm:$false -ErrorAction SilentlyContinue

Register-ScheduledTask -TaskName RackReader -Action $action -Trigger $trigger -Settings $settings | Out-Null
Start-ScheduledTask -TaskName RackReader
Write-Host "RackReader is running and will start at every logon."
Write-Host "Open https://jensenlab.github.io/RackReader/  (or http://127.0.0.1:8000)"
