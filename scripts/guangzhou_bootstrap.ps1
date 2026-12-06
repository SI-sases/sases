param(
  [string]$Url = "http://47.96.87.147:8001/static/downloads/sases-portable.zip",
  [string]$Sha256 = "91b1134568f2c202f5ce66baede83ecd88c1ea43f0ef58091744e6e310d5d762",
  [string]$Target = "D:\sases",
  [string]$Server = "http://127.0.0.1:8099",
  [string]$EnrollmentCode = "",
  [string]$ClientId = "",
  [string]$NodeId = "node-GZ"
)
$ErrorActionPreference = "Stop"
$tmp = Join-Path $env:TEMP "sases-portable.zip"
Write-Host "download $Url"
Invoke-WebRequest -Uri $Url -OutFile $tmp -UseBasicParsing
$hash = (Get-FileHash $tmp -Algorithm SHA256).Hash.ToLower()
if ($hash -ne $Sha256.ToLower()) { throw "sha256 mismatch: $hash" }
if (Test-Path $Target) {
  $backup = "$Target.bak-" + (Get-Date -Format "yyyyMMddHHmmss")
  Move-Item $Target $backup
}
New-Item -ItemType Directory -Force -Path $Target | Out-Null
Expand-Archive -Path $tmp -DestinationPath $Target -Force
if ($EnrollmentCode) {
  & (Join-Path $Target "python-embed\python.exe") -m agi.client_agent --server $Server --enroll-code $EnrollmentCode --client-id $ClientId --node-id $NodeId
}
Start-Process -FilePath (Join-Path $Target "SASES启动器.exe")
Write-Host "started $Target"
