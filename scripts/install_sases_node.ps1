param(
    [string]$TaskName = "SASES Node",
    [switch]$Uninstall,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root "python-embed\python.exe"
if (-not (Test-Path $python)) {
    $python = (Get-Command python -ErrorAction Stop).Source
}
$script = Join-Path $root "scripts\link_agent.py"
if (-not (Test-Path $script)) {
    throw "link_agent.py not found: $script"
}

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed scheduled task: $TaskName"
    } else {
        Write-Host "Scheduled task not found: $TaskName"
    }
    return
}

if (-not (Test-Path (Join-Path $root ".env"))) {
    Write-Warning "No .env in $root; link_agent will fall back to data\link_hub.token"
}

$action = New-ScheduledTaskAction -Execute $python -Argument "scripts\link_agent.py" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 3650) -StartWhenAvailable

if ($DryRun) {
    Write-Host "Would register: $TaskName"
    Write-Host "Execute: $python"
    Write-Host "Args: scripts\link_agent.py"
    Write-Host "WorkDir: $root"
    Write-Host "Trigger: AtStartup; RunAs: SYSTEM"
    return
}

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName
Write-Host "Installed and started scheduled task: $TaskName"
