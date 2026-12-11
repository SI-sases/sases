param(
  [string]$OldRoot = 'D:\sases-final80',
  [string]$NewRoot = 'D:\sases-final84',
  [string]$PackageUrl = 'https://vessel-goal-diamonds-blowing.trycloudflare.com/static/downloads/sases-client-20261211-final84.zip',
  [string]$Sha256 = '89f80f834c42b08b978eb545c12008e6ff6393c9f3f91efc085063ebea93288d'
)
$ErrorActionPreference = 'Stop'
$zip = Join-Path $env:TEMP 'sases-final84.zip'
$swap = Join-Path $env:TEMP 'sases-swap84.ps1'
Invoke-WebRequest -Uri $PackageUrl -OutFile $zip -UseBasicParsing
$actual = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
if ($actual -ne $Sha256.ToLower()) { throw "sha256 mismatch: $actual" }
if (Test-Path $NewRoot) { Remove-Item $NewRoot -Recurse -Force }
Expand-Archive -Path $zip -DestinationPath $NewRoot -Force
@'
param($old, $new)
Start-Sleep -Seconds 3
$backup = "D:\sases-final80_backup_$(Get-Date -Format yyyyMMdd_HHmmss)"
New-Item -ItemType Directory -Path $backup -Force | Out-Null
Get-Process python,pythonw -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process |
  Where-Object { $_.ExecutablePath -like "$old*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
foreach($p in 'core','static','scripts','launcher','harness_modules') {
  if(Test-Path "$old\$p") { Copy-Item "$old\$p" "$backup\$p" -Recurse -Force }
}
foreach($p in 'core','static','scripts','launcher','harness_modules') {
  if(Test-Path "$new\$p") { Copy-Item "$new\$p" "$old\$p" -Recurse -Force }
}
Copy-Item "$new\SASES启动器.exe" "$old\SASES启动器.exe" -Force
Copy-Item "$new\client_version.json" "$old\client_version.json" -Force
Start-Process "$old\SASES启动器.exe"
'@ | Set-Content $swap -Encoding UTF8
Start-Process powershell -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',$swap,'-old',$OldRoot,'-new',$NewRoot -WindowStyle Hidden
"staged=$NewRoot backup_script=$swap"
