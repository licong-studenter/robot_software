param(
  [int]$Port = 8765,
  [string]$RosRoot = 'C:\dev\rolling',
  [string]$Token = ''
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $RosRoot '.pixi\envs\default\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  throw "ROS Python not found at $python"
}

$env:ROBOTSTUDIO_ROS_ROOT = $RosRoot
$env:PYTHONPATH = (Join-Path $RosRoot 'Lib\site-packages') + ';' + (Join-Path $projectRoot 'gateway')
$env:PATH = (Join-Path $RosRoot 'Scripts') + ';' + (Join-Path $RosRoot 'bin') + ';' + (Join-Path $RosRoot 'Library\bin') + ';' + $env:PATH
$env:PATH = (Join-Path $RosRoot '.pixi\envs\default\Scripts') + ';' + (Join-Path $RosRoot '.pixi\envs\default\Library\bin') + ';' + (Join-Path $RosRoot '.pixi\envs\default') + ';' + $env:PATH
$env:AMENT_PREFIX_PATH = $RosRoot
$env:COLCON_PREFIX_PATH = $RosRoot
$env:ROS_DISTRO = 'rolling'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$env:ROBOTSTUDIO_WORKSPACES = if ($env:ROBOTSTUDIO_WORKSPACES) { $env:ROBOTSTUDIO_WORKSPACES } else { 'C:\dev\robotstudio_workspaces' }
$env:ROBOTSTUDIO_RUNS = if ($env:ROBOTSTUDIO_RUNS) { $env:ROBOTSTUDIO_RUNS } else { 'C:\dev\robotstudio_runs' }

$argsList = @('-m', 'robotstudio_gateway', '--port', "$Port", '--project-root', $projectRoot)
if ($Token) {
  $argsList += @('--token', $Token)
}

Set-Location -LiteralPath $projectRoot
& $python @argsList
