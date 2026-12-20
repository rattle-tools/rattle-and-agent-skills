# Rattle + Agent Skills proof of concept

This project connects a formally verified Rattle policy to a Claude Code skill and hook.

## Explore the POC visually

[Open the interactive story of Agent Skills, Rattle, and the local E2E flow](https://rattle-tools.github.io/rattle-and-agent-skills/)

The story explains the problem space first, then shows how a selected behavioral
rule becomes a proved and compiled policy gate enforced by a runtime hook.

## Why

Agent Skills are behavioral policies, not just prompt templates. They say things such as:

- inspect the target before editing it;
- do not claim success when tests failed;
- stay inside the approved workspace;
- preserve an invariant across several tool calls.

Today, these rules are usually expressed as natural-language instructions. That creates a verification gap:

| Layer | What it provides | What it cannot prove |
|---|---|---|
| Skill description | Tells the model what behavior is wanted | That the model will always follow it |
| Hook or permission rule | Can block selected tool calls | That the underlying behavioral rule is logically satisfied |
| Unit tests | Check selected examples | That the rule holds for every possible input state |
| Java, Go, or Rust types | Catch many structural errors | Arbitrary policy postconditions unless extra verification tools are added |

Rattle is useful here because contracts are part of the program and are checked by a theorem prover during the build. A policy can state an `ensures` condition, Rattle can prove that the implementation satisfies it for all valid inputs, and the same verified program can be compiled into an executable gate used by a Claude Code hook.

That combination—behavioral contracts, proof obligations, and a native executable in one toolchain—is still unusual. Rust, Java, and Go can participate in a larger verification system, but they do not normally make an agent-policy postcondition a standard compile-time obligation by themselves. Rattle therefore covers a gap between a skill's natural-language intent and the tool call that actually executes.

This POC is an experiment, not a production security boundary.

## What

- `verified/src/lib.rt` defines two formal behavioral rules:
  - writing is allowed only after inspection;
  - success may be reported only after tests pass.
- The current Claude hook integration enforces the first rule only. The second rule is formally proved but is not yet connected to a Claude success/reporting event.
- `verified/proofs/Lib.antt` proves those contracts.
- `verified/src/main.rt` exposes the policy as the `policy_gate` executable.
- `.claude/skills/safe-code-change/SKILL.md` describes the skill so Claude can select it from the task context.
- `.claude/settings.json` installs `PreToolUse` and `PostToolUse` hooks.
- `scripts/e2e_compiled_hook.py` tests the real compiled gate through the Claude hook.

The expected enforcement is:

```text
Write before inspection  -> deny
Read/Glob/Grep           -> records inspection
Write after inspection   -> allow
```

## How

Claude chooses the skill from its description. It does not need the skill name in the user prompt. Before a write, the hook calls `policy_gate`; the hook returns Claude Code's `allow` or `deny` decision from the compiled policy result.

The native Linux GitHub Actions run proves the compiled path. The local macOS helper uses a small portable reference gate because the current Rattle executable targets x86-64 Linux.

## Run the compiled-contract experiment in GitHub Actions

This is the supported cross-platform path. It does not install Claude and does not require an Anthropic API key. GitHub Actions runs the compiled Rattle executable and feeds the Claude-compatible hook controlled tool events.

1. Fork this repository.
2. Open the **Actions** tab in your fork and enable workflows if GitHub asks.
3. Select **Rattle skill policy proof**.
4. Click **Run workflow** on the `main` branch.
5. Open the completed run and inspect the **Run Claude hook E2E against compiled policy** step.
6. Download `rattle-verified-policy` from the **Artifacts** section.

The expected proof is:

```text
before inspection: deny
after unrelated inspection: deny
after target-directory inspection: allow
after write: deny until re-inspection
compiled gate: verified
```

This verifies the compiled contract against the hook adapter without requiring a Claude instance. Claude Code is only one possible caller of the adapter; another agent runtime can use the same executable.

## Local E2E experiment

The local E2E uses the already-published Rattle executable. It does not install
Rattle or Bazel. Because the current executable is x86-64 Linux, the installer
runs it inside a small Docker container. On ARM Macs, the container uses QEMU
with an emulated AVX2 CPU; on Linux and Windows, Docker supplies the compatible
Linux runtime.

One-shot setup from a fresh machine:

macOS or Linux:

```sh
git clone https://github.com/rattle-tools/rattle-and-agent-skills.git && cd rattle-and-agent-skills && bash scripts/setup_local_e2e.sh
```

Windows PowerShell:

```powershell
git clone https://github.com/rattle-tools/rattle-and-agent-skills.git; Set-Location rattle-and-agent-skills; powershell -ExecutionPolicy Bypass -File scripts/setup_local_e2e.ps1
```

If the repository is already cloned, run the installer directly:

```sh
bash scripts/setup_local_e2e.sh
```

On Windows:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_local_e2e.ps1
```

The Windows installer supports Claude Code natively. The current FreeHand
release is not advertised as native Windows support; use WSL2 for FreeHand.

For the full prerequisite, installation, generated-files, platform, and cleanup
details, see [Local E2E installation guide](docs/local-e2e-installation.md).

The deterministic test can be repeated without a model credential:

```sh
python3 scripts/run_local_e2e.py
```

Expected output:

```text
write before inspection: deny
inspection: allow
write after inspection: allow
write after modification without re-inspection: deny
compiled Rattle contract: verified
local FreeHand-compatible E2E: passed
```

The installer asks which agent runtime to configure:

```text
1) Claude Code
2) Microsoft FreeHand
```

It then installs only the selected runtime's prerequisites, configures that
runtime's hook, and runs the shared deterministic test. The compiled policy and
Docker runtime are identical for both choices.

For Claude Code:

```sh
./scripts/run_claude_local_e2e.sh
```

The launcher uses the project `.claude` hook configuration and sets
`RATTLE_POLICY_GATE` to the Docker-backed runner before starting Claude Code.
Authenticate Claude Code locally first; the installer does not handle or store
that account credential.

For Microsoft FreeHand:

```sh
./scripts/run_freehand_local_e2e.sh
```

The launcher uses an isolated `.poc/freehand-home` configuration containing the
`pre_bash` and `post_bash` hooks. Authenticate FreeHand locally first; the
installer does not handle or store that account credential.

The deterministic test is the reproducible baseline. The live model run is an
agent demonstration and may choose different commands, so its trace is not a
replacement for the deterministic check.

## CI workflow details

The workflow is `.github/workflows/rattle-skill-proof.yml`. It proves the Rattle policy, rejects the intentionally unsafe policy, tests the compiled gate with states `0` and `1`, runs the Claude-compatible hook E2E harness, and uploads `rattle-verified-policy`.

The artifact contains the compiled `policy_gate` executable and Rattle proof outputs.

## Limitations

The artifact is a Linux x86-64 executable. Native execution on Apple Silicon is not supported by this POC. The local helper therefore demonstrates Claude Code and the hook with a portable reference gate; the GitHub Actions test is the evidence for the compiled Rattle gate.
