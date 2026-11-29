param(
  [string]$Url = "http://47.96.87.147:8001/static/downloads/sases-portable.zip",
  [string]$Sha256 = "fe9c1e8ebb5d734b6f1e263e893382040fd368a23055afa4817362a4a4aff10e",
  [string]$Target = "D:\sases"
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
Start-Process -FilePath (Join-Path $Target "SASES启动器.exe")
Write-Host "started $Target"
