<#
Runs the Delta Demo worker from Windows Task Scheduler.
The worker itself enforces the configured IST trading window and the
DEMO_EXECUTION_ENABLED setting in .env.
#>

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner = Join-Path $projectRoot 'run_paper_trading.py'
$logDirectory = Join-Path $projectRoot 'logs'
$logFile = Join-Path $logDirectory 'paper_trading_worker.log'

if (-not (Test-Path -LiteralPath $python)) {
    throw "Virtual environment Python was not found: $python"
}

New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
Set-Location -LiteralPath $projectRoot
& $python $runner --loop --poll-seconds 60 *>> $logFile
exit $LASTEXITCODE
