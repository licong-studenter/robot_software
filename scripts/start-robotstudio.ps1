param(
  [switch]$NoGateway
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$extensionRoot = Join-Path $projectRoot 'extension'
$frontendDist = Join-Path $projectRoot 'frontend\dist'
$mediaDist = Join-Path $extensionRoot 'media\dist'

if (-not (Test-Path -LiteralPath (Join-Path $frontendDist 'index.html'))) {
  throw 'Frontend is not built. Run scripts/build.ps1 first.'
}

if (Test-Path -LiteralPath $mediaDist) {
  $resolvedMedia = (Resolve-Path -LiteralPath $mediaDist).Path
  $expectedMedia = [System.IO.Path]::GetFullPath($mediaDist)
  if ($resolvedMedia -ne $expectedMedia) {
    throw "Refusing to clean unexpected media path: $resolvedMedia"
  }
  Remove-Item -LiteralPath $resolvedMedia -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $mediaDist | Out-Null
Copy-Item -Path (Join-Path $frontendDist '*') -Destination $mediaDist -Recurse -Force

if (-not $NoGateway) {
  $gatewayScript = Join-Path $PSScriptRoot 'start-gateway.ps1'
  $gateway = Start-Process -FilePath 'powershell.exe' -ArgumentList @(
    '-ExecutionPolicy', 'Bypass', '-File', $gatewayScript
  ) -WindowStyle Hidden -PassThru
  $deadline = (Get-Date).AddSeconds(20)
  $ready = $false
  while ((Get-Date) -lt $deadline) {
    try {
      $client = [System.Net.Sockets.TcpClient]::new()
      $client.Connect('127.0.0.1', 8765)
      $client.Dispose()
      $ready = $true
      break
    } catch {
      Start-Sleep -Milliseconds 350
    }
  }
  if (-not $ready) {
    Write-Warning 'Gateway did not become ready within 20 seconds. RobotStudio will start offline.'
  }
}

$code = Get-Command code -ErrorAction SilentlyContinue
if (-not $code) {
  throw 'VS Code command `code` is not on PATH.'
}

& $code.Source --extensionDevelopmentPath="$extensionRoot" --new-window "$projectRoot"
