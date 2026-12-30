
# Erstelle Task Scheduler Job fuer Mem0-Auto-Start
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -File `"$PSScriptRoot\mem0-server.ps1`" -Action start" `
    -WorkingDirectory $PSScriptRoot

$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

# Task erstellen oder aktualisieren
Register-ScheduledTask `
    -TaskName "Mem0-Stack-AutoStart" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -User $env:USERNAME `
    -RunLevel Highest `
    -Force `
    -Description "Startet Mem0-Stack (PostgreSQL + Qwen LLM + Nomic Embed) bei Windows-Login"

Write-Host "Task erstellt: Mem0-Stack-AutoStart"
Get-ScheduledTask -TaskName "Mem0-Stack-AutoStart" | Format-List TaskName, State
