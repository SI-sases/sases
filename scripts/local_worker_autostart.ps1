# SASES local sub-agent worker autostart (no admin required)
$ErrorActionPreference = 'SilentlyContinue'
$root = 'C:\Users\xiaomai\sases'
$python = Join-Path $root 'venv312\Scripts\python.exe'
$token = Join-Path $root 'data\agi.fleet.token'
$logDir = 'D:\SASES-Tasks'
if (!(Test-Path $logDir)) { New-Item -ItemType Directory -Force $logDir | Out-Null }
$out = Join-Path $logDir 'local_worker_autostart.log'
$running = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*-m agi.local_worker*' }
if ($running) { Add-Content $out ("{0} already running" -f (Get-Date -Format s)); exit 0 }
if (!(Test-Path $python) -or !(Test-Path $token)) { Add-Content $out ("{0} missing python/token" -f (Get-Date -Format s)); exit 1 }
Start-Process -FilePath $python -ArgumentList @('-m','agi.local_worker','--server','http://127.0.0.1:8099','--token-file',$token,'--loop','--workers','2') -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError ($out + '.err')
