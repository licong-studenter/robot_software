param(
  [string]$SourceRoot = '',
  [switch]$Force
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $SourceRoot) {
  $SourceRoot = Split-Path -Parent $projectRoot
}
$target = Join-Path $projectRoot 'desktop\model-seed'
$expected = [System.IO.Path]::GetFullPath($target)

if (Test-Path -LiteralPath $target) {
  if (-not $Force) {
    Write-Host "Model seed already exists: $target"
    exit 0
  }
  $resolved = (Resolve-Path -LiteralPath $target).Path
  if ($resolved -ne $expected) {
    throw "Refusing to clean unexpected model seed path: $resolved"
  }
  [System.IO.Directory]::Delete($resolved, $true)
}

New-Item -ItemType Directory -Force -Path $target | Out-Null
$folders = @(
  'robot_descriptions',
  'easynav_playgrounds',
  'gazebo_ros_l515',
  'gz_ros2_control',
  'navigation2',
  'moveit2'
)

foreach ($folder in $folders) {
  $source = Join-Path $SourceRoot $folder
  if (-not (Test-Path -LiteralPath $source)) { continue }
  $destination = Join-Path $target $folder
  Write-Host "Staging $folder ..."
  $roboArgs = @(
    $source, $destination, '/E', '/R:2', '/W:1', '/NFL', '/NDL', '/NJH', '/NJS',
    '/XD', '.git', 'node_modules', 'build', 'install', 'log', '.venv', '__pycache__', '.pytest_cache',
    '/XF', '*.pyc', '*.pyo'
  )
  & robocopy @roboArgs | Out-Null
  if ($LASTEXITCODE -ge 8) {
    throw "Robocopy failed for $folder with code $LASTEXITCODE"
  }
}

$size = (Get-ChildItem -LiteralPath $target -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host "Model seed ready: $target ($([math]::Round($size / 1GB, 2)) GB)" -ForegroundColor Green
