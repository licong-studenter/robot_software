param(
  [string]$VscodeRoot = 'C:\Users\30697\Desktop\机器人软件\vscode'
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$resolvedVscode = (Resolve-Path -LiteralPath $VscodeRoot).Path
$extensionsRoot = Join-Path $resolvedVscode 'extensions'
if (-not (Test-Path -LiteralPath $extensionsRoot)) {
  throw "VS Code extensions directory not found: $extensionsRoot"
}
$target = Join-Path $extensionsRoot 'robotstudio'

& (Join-Path $PSScriptRoot 'build.ps1')

if (Test-Path -LiteralPath $target) {
  Remove-Item -LiteralPath $target -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item -LiteralPath (Join-Path $projectRoot 'extension\dist') -Destination $target -Recurse
Copy-Item -LiteralPath (Join-Path $projectRoot 'extension\media') -Destination $target -Recurse
Copy-Item -LiteralPath (Join-Path $projectRoot 'extension\package.json') -Destination $target
Write-Host "RobotStudio extension installed into $target" -ForegroundColor Green
Write-Host 'Rebuild the VS Code fork with `npm run compile` or the normal gulp build.' -ForegroundColor Yellow
