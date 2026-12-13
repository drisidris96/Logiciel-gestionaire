#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Registers SMART GESTION HTTPS server as an automatic Windows startup task with failure recovery.
#>
$ScriptPath = Join-Path $PSScriptRoot "start-prod-https.bat"
$Action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$ScriptPath`""
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -RestartCount 5 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Days 365)

Register-ScheduledTask `
    -TaskName "SMART_GESTION_Server" `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -User "SYSTEM" `
    -RunLevel Highest `
    -Force | Out-Null

Write-Host "SMART_GESTION_Server registered for automatic startup & recovery." -ForegroundColor Green
