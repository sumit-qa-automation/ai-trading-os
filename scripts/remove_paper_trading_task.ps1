<# Remove the Windows scheduled Delta Demo worker. #>

$ErrorActionPreference = 'Stop'
Unregister-ScheduledTask -TaskName 'AI-Trading-OS-Delta-Demo' -Confirm:$false -ErrorAction Stop
Write-Host "Scheduled task 'AI-Trading-OS-Delta-Demo' removed."
