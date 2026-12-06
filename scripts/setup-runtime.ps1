param(
  [switch]$CpuOnly
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $projectRoot 'runtime'
$python = 'C:\Users\30697\AppData\Local\Programs\Python\Python312\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  $python = 'python'
}

if (-not (Test-Path -LiteralPath (Join-Path $runtime '.venv'))) {
  & $python -m venv (Join-Path $runtime '.venv')
}

$venvPython = Join-Path $runtime '.venv\Scripts\python.exe'
& $venvPython -m pip install --upgrade pip
if ($CpuOnly) {
  & $venvPython -m pip install torch --index-url https://download.pytorch.org/whl/cpu
} else {
  & $venvPython -m pip install torch --index-url https://download.pytorch.org/whl/cu128
}
& $venvPython -m pip install -e "$runtime[train]"
Write-Host 'RobotStudio training runtime installed.' -ForegroundColor Green
