<#
.SYNOPSIS
Registers or removes a daily Windows Task Scheduler job for the Fear & Greed Agent.

.EXAMPLE
.\setup_task_scheduler.ps1 -Time "16:30"

.EXAMPLE
.\setup_task_scheduler.ps1 -Uninstall
#>
param(
    [string]$TaskName = "FearGreedDailyAlertAgent",
    [string]$Time = "16:30",
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed scheduled task '$TaskName'."
    } else {
        Write-Host "Scheduled task '$TaskName' was not found."
    }
    exit 0
}

$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$batPath = Join-Path $projectDir "run_agent.bat"

if (-not (Test-Path -LiteralPath $batPath)) {
    throw "Could not find $batPath"
}

$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$batPath`"" -WorkingDirectory $projectDir
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Daily US Stock Market Fear & Greed 7-indicator check and email alert agent." `
    -Force | Out-Null

Write-Host "Scheduled task '$TaskName' registered to run daily at $Time."
Write-Host "Logs are saved to: $(Join-Path $projectDir 'logs\agent.log')"
Write-Host "To test immediately: Start-ScheduledTask -TaskName '$TaskName'"
