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

try {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
    Start-ScheduledTask -TaskName $TaskName
    Write-Host "Installed and started scheduled task: $TaskName"
} catch {
    # Non-admin fallback: a hidden script in the user's Startup folder.
    $vbs = Join-Path $root "scripts\sases_node.vbs"
    $code = 'Set sh=CreateObject("WScript.Shell")' + "`r`n" +
            'sh.CurrentDirectory="' + $root + '"' + "`r`n" +
            'sh.Run """' + $python.Replace('python.exe','pythonw.exe') + '"" ""scripts\link_agent.py""",0,False'
    Set-Content -Path $vbs -Value $code -Encoding ASCII
    $startup = [Environment]::GetFolderPath('Startup')
    $lnk = Join-Path $startup ($TaskName + '.lnk')
    $ws = New-Object -ComObject WScript.Shell
    $shortcut = $ws.CreateShortcut($lnk)
    $shortcut.TargetPath = Join-Path $env:WINDIR 'System32\wscript.exe'
    $shortcut.Arguments = '"' + $vbs + '"'
    $shortcut.WorkingDirectory = $root
    $shortcut.WindowStyle = 7
    $shortcut.Save()
    Start-Process -FilePath (Join-Path $env:WINDIR 'System32\wscript.exe') -ArgumentList ('"' + $vbs + '"') -WindowStyle Hidden
    Write-Host "Scheduled task denied; installed hidden startup shortcut: $lnk"
}
