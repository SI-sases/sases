# SASES desktop command listener autostart (same-account auto execute)
$ErrorActionPreference = 'SilentlyContinue'
$root = 'C:\Users\xiaomai\sases'
$python = Join-Path $root 'venv312\Scripts\python.exe'
$token = Join-Path $root 'data\sases.token'
$logDir = 'D:\SASES-Tasks'
if (!(Test-Path $logDir)) { New-Item -ItemType Directory -Force $logDir | Out-Null }
$out = Join-Path $logDir 'desktop_command_autostart.log'
$running = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*desktop_command_agent.py*' }
if ($running) { Add-Content $out ("{0} already running" -f (Get-Date -Format s)); exit 0 }
if (!(Test-Path $python) -or !(Test-Path $token)) { Add-Content $out ("{0} missing python/token" -f (Get-Date -Format s)); exit 1 }
Start-Process -FilePath $python -ArgumentList @('scripts\desktop_command_agent.py','--server','https://vessel-goal-diamonds-blowing.trycloudflare.com','--token-file',$token,'--device-id','desktop','--interval','3') -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError ($out + '.err')
