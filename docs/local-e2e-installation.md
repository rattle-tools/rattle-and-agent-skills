# Local E2E installation guide

This guide contains the detailed installation and runtime behavior for the local
compiled-policy experiment. The main README contains only the short command.

## What the installer prepares

The installer prepares four local components:

```text
agent CLI (Claude Code or FreeHand)
    ↓
agent-specific hook adapter
    ↓
Docker image: rattle-policy-runtime:local
    ↓
published policy_gate-linux-x86_64
```

The Rattle compiler and Bazel are not installed on the user machine. The
published policy executable is downloaded from the versioned GitHub Release
`v0.1.0` and checked against its pinned SHA-256 digest before use.

The Docker image contains Alpine Linux and `qemu-x86_64`. This lets an ARM64
Mac run the x86-64 Linux policy while emulating the AVX2 CPU instructions used
by the current artifact.

## Prerequisites

The installer checks these prerequisites and asks before installing anything
missing:

| Component | macOS/Linux | Windows |
|---|---|---|
| Python 3 | installed or offered through Homebrew/package manager | installed or offered through `winget` |
| Docker | Docker Desktop or Docker Engine | Docker Desktop |
| Claude Code | npm package, when selected | npm package, when selected |
| FreeHand | official installer, when selected | use WSL2; native Windows FreeHand is not advertised |

Docker must be running before the E2E can execute. On macOS, the installer can
open Docker Desktop and wait for its daemon.

## Run the installer

From a fresh machine, clone the public repository and start setup in one command.

macOS or Linux:

```sh
git clone https://github.com/rattle-tools/rattle-and-agent-skills.git && cd rattle-and-agent-skills && bash scripts/setup_local_e2e.sh
```

Windows PowerShell:

```powershell
git clone https://github.com/rattle-tools/rattle-and-agent-skills.git; Set-Location rattle-and-agent-skills; powershell -ExecutionPolicy Bypass -File scripts/setup_local_e2e.ps1
```

If the repository is already cloned, run the platform installer directly:

```sh
bash scripts/setup_local_e2e.sh
```

or on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_local_e2e.ps1
```

The installer first asks which agent runtime to configure:

```text
1) Claude Code
2) Microsoft FreeHand
```

It then asks for confirmation before installing prerequisites, downloading the
artifact, building the Docker image, writing hook configuration, and running the
deterministic test.

Answering `N` cancels before installation or project configuration begins.

## Files created locally

The installer creates or updates these paths:

```text
.poc/policy_gate
.poc/artifact.json
.poc/freehand-home/config.json       # FreeHand selection only
.poc/fixture/                         # disposable fixture directory
.claude/settings.local.json          # Claude selection only
.claude/policy-state/                 # Claude hook state
```

If `.claude/settings.local.json` already exists, it is backed up as:

```text
.claude/settings.local.json.backup.<timestamp>
```

The installer does not silently discard existing local Claude settings.

## Deterministic verification

The installer runs this test automatically. It does not call a model and does
not require an AI account:

```sh
python3 scripts/run_local_e2e.py
```

The test uses a temporary fixture and verifies:

```text
write before inspection                  → deny
inspect target                           → allow
write after inspection                   → allow
write after modification without reread  → deny
```

The hook calls the Docker-backed executable for the allow/deny decision. The
Python adapter does not replace the Rattle policy.

To test the Claude-compatible hook directly after setup:

```sh
RATTLE_POLICY_GATE="$PWD/scripts/policy_gate_runner.py" \
RATTLE_POLICY_ARTIFACT="$PWD/.poc/policy_gate" \
RATTLE_POLICY_IMAGE=rattle-policy-runtime:local \
python3 scripts/e2e_compiled_hook.py
```

## Run the selected agent

### Claude Code

Authenticate Claude Code using its own local login flow, then run:

```sh
./scripts/run_claude_local_e2e.sh
```

The launcher creates `.poc/claude-fixture/`, exports the Docker-backed policy
runner, and starts Claude Code with the project hook configuration. The
installer does not collect, copy, or store Claude credentials.

Claude’s hook path is:

```text
Claude Code PreToolUse/PostToolUse
    → .claude/hooks/policy_hook.py
    → scripts/policy_gate_runner.py
    → Docker
    → policy_gate
```

### Microsoft FreeHand

After the deterministic test, setup offers to sign in to the experiment's
separate FreeHand profile. Accept to run FreeHand's browser login, or skip and
sign in later from the repository root:

```sh
FREEHAND_HOME="$PWD/.poc/freehand-home" freehand login
```

A plain `freehand login` uses your normal profile, not the experiment profile.
For API-key authentication, use the same `FREEHAND_HOME` prefix with
`freehand login openai` or `freehand login anthropic`.

Then start the live agent example:

```sh
./scripts/run_freehand_local_e2e.sh
```

The launcher checks the experiment profile with FreeHand's offline `status`
command before resetting the fixture or starting a model request. If credentials
are unavailable or the check fails, it prints the exact profile-scoped login
command and stops. A successful status check confirms local credential presence,
not that the provider will accept them; expired or revoked logins can still fail
at runtime. Setup reuses existing credentials and preserves provider/model settings.

The launcher uses `FREEHAND_HOME=.poc/freehand-home`. The generated FreeHand
configuration registers:

```text
pre_bash  → scripts/freehand_policy_hook.py
post_bash → scripts/freehand_policy_hook.py
```

FreeHand’s hook receives proposed bash commands. The adapter uses conservative
shell parsing and only treats recognized inspection commands as inspection
 evidence. Unrecognized commands do not authorize a write.

## Platform behavior

| Host | Current behavior |
|---|---|
| Linux x86-64 | Docker runs the compiled policy directly or through the same runtime image |
| Linux ARM64 | Docker runs the x86-64 policy through QEMU |
| macOS Intel | Docker runs the x86-64 policy through the Linux runtime |
| macOS Apple Silicon | Docker/QEMU runs the x86-64 policy with emulated AVX2 |
| Windows x86/ARM | Docker Desktop provides the Linux runtime; Claude Code is the supported native agent choice |
| Windows + FreeHand | Use WSL2; native Windows FreeHand is not advertised by this POC |

This is cross-platform local execution through Docker, not native compilation of
the Rattle policy for every operating system.

## Authentication and credentials

The deterministic test uses no model credential.

The optional live agent run uses the user’s own local authentication. FreeHand
stores its experiment login in the ignored `.poc/freehand-home/` directory.
The installer does not copy credentials from your normal profile, commit them,
upload them to GitHub, or include them in the Docker image. Deleting `.poc/`
also deletes that experiment login.

## Cleanup

The project-local state can be removed with:

```sh
rm -rf .poc .claude/policy-state .claude/settings.local.json
```

Before deleting `.claude/settings.local.json`, restore the most recent
`.claude/settings.local.json.backup.<timestamp>` if the installer created one.

Docker cleanup is optional:

```sh
docker image rm rattle-policy-runtime:local
```

## Scope

The deterministic E2E proves that the compiled Rattle policy controls the
adapter’s allow/deny decision for the modeled inspection-before-write rule. It
does not prove that every model will choose the correct skill, that every shell
command is classified perfectly, or that the whole agent runtime is a
production security boundary.
