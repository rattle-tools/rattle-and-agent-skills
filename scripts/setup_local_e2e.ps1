$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root

Write-Host "This installer will prepare the local Rattle Agent Skill E2E on Windows."
Write-Host "The compiled Rattle policy will run inside Docker/QEMU; Rattle itself is not installed."
Write-Host "Select the local agent runtime:"
Write-Host "  1) Claude Code"
Write-Host "  2) Microsoft FreeHand"
$runtimeChoice = Read-Host 'Runtime [1/2]'
if ($runtimeChoice -eq '1') { $Runtime = 'claude'; $RuntimeName = 'Claude Code' }
elseif ($runtimeChoice -eq '2') { $Runtime = 'freehand'; $RuntimeName = 'Microsoft FreeHand' }
else { Write-Host 'Cancelled.'; exit 0 }

Write-Host "The installer will check/install Python, Docker, and $RuntimeName; download the published policy;"
Write-Host "build the Docker/QEMU runtime; configure the $RuntimeName hook; and run a disposable deterministic E2E."
Write-Host "No model request or API credential is used by the deterministic test."
$answer = Read-Host 'Continue? [y/N]'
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

if ($Runtime -eq 'claude') {
    if (-not (Has-Command 'npm')) {
        $answer = Read-Host 'npm is missing. Install Node.js with winget? [y/N]'
        if ($answer -notmatch '^(y|yes)$') { throw 'npm is required for Claude Code.' }
        winget install --id OpenJS.NodeJS.LTS --exact --accept-package-agreements --accept-source-agreements
    }
    if (-not (Has-Command 'claude')) {
        $answer = Read-Host 'Claude Code is missing. Install it with npm? [y/N]'
        if ($answer -notmatch '^(y|yes)$') { throw 'Claude Code is required.' }
        npm install --global @anthropic-ai/claude-code
    }
    if (-not (Has-Command 'claude')) { throw 'Claude Code is not on PATH after installation.' }
} else {
    throw 'Native Windows FreeHand is not supported by the current FreeHand release. Run this setup inside WSL2, or select Claude Code on Windows.'
}

& $Python scripts/download_policy_artifact.py
docker build --tag rattle-policy-runtime:local docker/policy-runtime
New-Item -ItemType Directory -Force .poc/freehand-home, .poc/fixture, .claude/policy-state | Out-Null

if ($Runtime -eq 'claude') {
    if (Test-Path .claude/settings.local.json) {
        $backup = ".claude/settings.local.json.backup.$(Get-Date -Format yyyyMMddHHmmss)"
        Copy-Item .claude/settings.local.json $backup
        Write-Host "Backed up existing .claude/settings.local.json to $backup"
    }
    $Hook = (Join-Path $Root '.claude/hooks/policy_hook.py').Replace('\', '/')
    $Settings = @"
{
  "hooks": {
    "PreToolUse": [{"matcher": "Write|Edit|NotebookEdit", "hooks": [{"type": "command", "command": "$Python $Hook"}]}],
    "PostToolUse": [{"matcher": "Read|Glob|Grep|Write|Edit|NotebookEdit", "hooks": [{"type": "command", "command": "$Python $Hook"}]}]
  }
}
"@
    $Settings | Set-Content .claude/settings.local.json -Encoding utf8
} else {
    $Hook = (Join-Path $Root 'scripts/freehand_policy_hook.py').Replace('\', '/')
    @"
{
  "hooks": {
    "pre_bash": [{"command": "$Python $Hook", "timeout_s": 30}],
    "post_bash": [{"command": "$Python $Hook", "timeout_s": 30}]
  }
}
"@ | Set-Content .poc/freehand-home/config.json -Encoding utf8
}

$env:RATTLE_POLICY_GATE = (Join-Path $Root '.poc/policy_gate')
$env:RATTLE_POLICY_IMAGE = 'rattle-policy-runtime:local'
& $Python scripts/run_local_e2e.py
if ($LASTEXITCODE -ne 0) { throw 'Local E2E failed.' }

Write-Host ''
Write-Host "Local E2E setup complete for $RuntimeName."
Write-Host "Deterministic test: $Python scripts/run_local_e2e.py"
if ($Runtime -eq 'claude') {
    Write-Host 'Authenticate Claude Code, then run: scripts/run_claude_local_e2e.sh'
} else {
    Write-Host 'Authenticate FreeHand, then run: scripts/run_freehand_local_e2e.sh'
}
Write-Host 'The compiled policy is executed through Docker; the Rattle compiler is not required.'
