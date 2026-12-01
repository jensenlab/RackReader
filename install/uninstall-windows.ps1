Stop-ScheduledTask -TaskName RackReader -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName RackReader -Confirm:$false -ErrorAction SilentlyContinue
Write-Host "RackReader service removed (scans stay in $env:USERPROFILE\RackReaderData)."
