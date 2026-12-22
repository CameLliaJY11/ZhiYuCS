# ---------------------------------------------------------------------------
# ZhiYu - one-command local start for Windows PowerShell
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Install
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Build -Port 8010
# ---------------------------------------------------------------------------
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$Install,
    [switch]$Build,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'

function Find-Npm {
    $cmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $cmd) { $cmd = Get-Command npm -ErrorAction SilentlyContinue }
    return $cmd
}

$npm = Find-Npm
$python = $null
if (Test-Path $VenvPython) {
    $python = $VenvPython
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $python = 'python'
} else {
    throw 'Python was not found. Install Python 3.11+ and add it to PATH.'
}

if ($Install) {
    if (-not (Test-Path $VenvPython)) {
        Write-Host 'Creating .venv ...'
        & python -m venv (Join-Path $Root '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Failed to create the virtual environment.' }
    }
    $python = $VenvPython
    Write-Host 'Installing Python dependencies ...'
    & $python -m pip install --upgrade pip
    & $python -m pip install -r (Join-Path $Backend 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Failed to install Python dependencies.' }

    if ($npm) {
        Write-Host 'Installing frontend dependencies ...'
        Push-Location $Frontend
        & $npm.Source install
        $installCode = $LASTEXITCODE
        Pop-Location
        if ($installCode -ne 0) { throw 'Failed to install frontend dependencies.' }
    } else {
        Write-Host 'Node.js/npm was not found. The prebuilt frontend will be used if present.'
    }
}

$distIndex = Join-Path $Frontend 'dist\index.html'
if ($Build -or -not (Test-Path $distIndex)) {
    if (-not $npm) { throw 'Frontend dist is missing and npm was not found. Install Node.js 22+.' }
    Push-Location $Frontend
    if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) {
        Write-Host 'Installing frontend dependencies ...'
        & $npm.Source install
    }
    Write-Host 'Building the frontend ...'
    & $npm.Source run build
    $buildCode = $LASTEXITCODE
    Pop-Location
    if ($buildCode -ne 0) { throw 'Frontend build failed.' }
}

New-Item -ItemType Directory -Force -Path (Join-Path $Root 'data') | Out-Null

$url = "http://127.0.0.1:$Port"
Write-Host ''
Write-Host "ZhiYu is starting at $url"
Write-Host 'First run creates data\auth.db plus per-tenant databases and seeds the demo data automatically.'
Write-Host 'Press Ctrl+C to stop.'
Write-Host ''

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($target)
        Start-Sleep -Seconds 2
        Start-Process $target
    } -ArgumentList $url | Out-Null
}

Push-Location $Backend
try {
    & $python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
