param(
  [switch]$SkipFrontend,
  [switch]$SkipModelSeed,
  [switch]$ForceModelSeed
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$desktop = Join-Path $projectRoot 'desktop'

if (-not $SkipFrontend) {
  & (Join-Path $PSScriptRoot 'build.ps1') -SkipExtension
}

if (-not $SkipModelSeed) {
  & (Join-Path $PSScriptRoot 'stage-model-seed.ps1') -Force:$ForceModelSeed
}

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

Push-Location $desktop
try {
  if (-not (Test-Path -LiteralPath 'node_modules')) {
    & $pnpm install
  }
  $env:ELECTRON_MIRROR = if ($env:ELECTRON_MIRROR) { $env:ELECTRON_MIRROR } else { 'https://npmmirror.com/mirrors/electron/' }
  $env:ELECTRON_BUILDER_BINARIES_MIRROR = if ($env:ELECTRON_BUILDER_BINARIES_MIRROR) { $env:ELECTRON_BUILDER_BINARIES_MIRROR } else { 'https://npmmirror.com/mirrors/electron-builder-binaries/' }
  & $pnpm run dist
} finally {
  Pop-Location
}

$exe = Get-ChildItem -LiteralPath (Join-Path $desktop 'release') -Filter 'RobotStudio-Setup-*.exe' |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1
if (-not $exe) {
  $exe = Get-ChildItem -LiteralPath (Join-Path $desktop 'release') -Filter 'RobotStudio-*-portable.exe' |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
}
if (-not $exe) {
  throw 'RobotStudio executable installer was not produced.'
}
Write-Host "RobotStudio installer: $($exe.FullName)" -ForegroundColor Green
