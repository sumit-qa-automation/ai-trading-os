<#
Registers a daily Windows Task Scheduler job for the Demo worker.
The task starts at 17:55 IST so startup recovery finishes before the default
18:00 trading window. It runs only while the user is logged in.
#>

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$worker = Join-Path $PSScriptRoot 'start_paper_trading_worker.ps1'
$taskName = 'AI-Trading-OS-Delta-Demo'

if (-not (Test-Path -LiteralPath $worker)) {
    throw "Worker script was not found: $worker"
}

$action = New-ScheduledTaskAction -Execute 'PowerShell.exe' -Argument (
    '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}"' -f $worker
)
$trigger = New-ScheduledTaskTrigger -Daily -At 5:55PM
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 4) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Write-Host "Scheduled task '$taskName' installed. It starts daily at 5:55 PM local time."
Write-Host "Logs: $projectRoot\logs\paper_trading_worker.log"
Write-Host "DEMO_EXECUTION_ENABLED remains controlled only by .env."
