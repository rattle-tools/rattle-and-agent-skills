$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root

Write-Host "This installer will prepare the local Rattle Agent Skill E2E on Windows."
Write-Host "It will check/install Python, Docker Desktop, and FreeHand; download the published policy;"
Write-Host "build the Docker/QEMU runtime; configure a project-local hook; and run a disposable E2E test."
Write-Host "The deterministic test makes no model request and uses no API credential."
$answer = Read-Host "Continue? [y/N]"
if ($answer -notmatch '^(y|yes)$') { Write-Host 'Cancelled.'; exit 0 }

function Has-Command($Name) { return [bool](Get-Command $Name -ErrorAction SilentlyContinue) }

if (-not (Has-Command 'py') -and -not (Has-Command 'python')) {
    $answer = Read-Host 'Python 3.10+ is missing. Install it with winget? [y/N]'
    if ($answer -notmatch '^(y|yes)$') { throw 'Python is required.' }
    winget install --id Python.Python.3.12 --exact --accept-package-agreements --accept-source-agreements
}

$Python = if (Has-Command 'py') { 'py' } else { 'python' }
if (-not (Has-Command 'docker')) {
    $answer = Read-Host 'Docker is missing. Install Docker Desktop with winget? [y/N]'
    if ($answer -notmatch '^(y|yes)$') { throw 'Docker Desktop is required.' }
    winget install --id Docker.DockerDesktop --exact --accept-package-agreements --accept-source-agreements
    Write-Host 'Start Docker Desktop, wait until it is ready, then press Enter.'
    Read-Host
}

docker info *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker is not running. Start Docker Desktop and rerun.' }

if (-not (Has-Command 'freehand')) {
    $answer = Read-Host 'FreeHand is missing. Install freehand-ai with pip? [y/N]'
    if ($answer -notmatch '^(y|yes)$') { throw 'FreeHand is required for the live adapter.' }
    & $Python -m pip install --user freehand-ai
}

& $Python scripts/download_policy_artifact.py
docker build --tag rattle-policy-runtime:local docker/policy-runtime
New-Item -ItemType Directory -Force .poc/freehand-home, .poc/fixture | Out-Null
$Hook = (Join-Path $Root 'scripts/freehand_policy_hook.py').Replace('\', '/')
@"
{
  "hooks": {
    "pre_bash": [{"command": "$Python $Hook", "timeout_s": 30}],
    "post_bash": [{"command": "$Python $Hook", "timeout_s": 30}]
  }
}
"@ | Set-Content .poc/freehand-home/config.json -Encoding utf8

$env:RATTLE_POLICY_GATE = (Join-Path $Root '.poc/policy_gate')
$env:RATTLE_POLICY_IMAGE = 'rattle-policy-runtime:local'
& $Python scripts/run_local_e2e.py
if ($LASTEXITCODE -ne 0) { throw 'Local E2E failed.' }
Write-Host ''
Write-Host 'Local E2E setup complete.'
Write-Host "Deterministic test: $Python scripts/run_local_e2e.py"
Write-Host "FreeHand home: $Root\.poc\freehand-home"
Write-Host 'The compiled policy is executed through Docker; the Rattle compiler is not required.'
