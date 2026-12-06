param(
  [switch]$SkipExtension
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $projectRoot 'frontend'
$extension = Join-Path $projectRoot 'extension'

$pnpmCommand = Get-Command pnpm -ErrorAction SilentlyContinue
if (-not $pnpmCommand) {
  $pnpmCandidates = @(
    (Join-Path $env:APPDATA 'npm\pnpm.cmd'),
    'C:\Users\30697\.cache\codex-runtimes\codex-primary-runtime\dependencies\bin\fallback\pnpm.cmd'
  )
  foreach ($candidate in $pnpmCandidates) {
    if (Test-Path -LiteralPath $candidate) {
      $pnpmCommand = Get-Item -LiteralPath $candidate
      break
    }
  }
}
if (-not $pnpmCommand) {
  throw 'pnpm was not found. Install Node.js 24 and run: corepack enable'
}
$pnpm = if ($pnpmCommand.Source) { $pnpmCommand.Source } else { $pnpmCommand.FullName }

Push-Location $frontend
try {
  & $pnpm install
  & $pnpm typecheck
  & $pnpm build
} finally {
  Pop-Location
}

if (-not $SkipExtension) {
  Push-Location $extension
  try {
    if (-not (Test-Path -LiteralPath 'node_modules')) {
      & $pnpm install
    }
    & $pnpm build
  } finally {
    Pop-Location
  }
}

$mediaDist = Join-Path $extension 'media\dist'
if (Test-Path -LiteralPath $mediaDist) {
  $resolvedMedia = (Resolve-Path -LiteralPath $mediaDist).Path
  $expectedMedia = [System.IO.Path]::GetFullPath($mediaDist)
  if ($resolvedMedia -ne $expectedMedia) {
    throw "Refusing to clean unexpected media path: $resolvedMedia"
  }
  Remove-Item -LiteralPath $resolvedMedia -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $mediaDist | Out-Null
Copy-Item -Path (Join-Path $frontend 'dist\*') -Destination $mediaDist -Recurse -Force
Write-Host 'RobotStudio build complete.' -ForegroundColor Green
