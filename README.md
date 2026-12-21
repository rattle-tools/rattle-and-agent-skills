# Rattle + Agent Skills proof of concept

This project connects a formally verified Rattle policy to an agent skill.

## Explore the POC visually

[Open the interactive story of Agent Skills, Rattle, and the local E2E flow](https://rattle-tools.github.io/rattle-and-agent-skills/)

The story explains the problem space first, then shows how a selected behavioral
rule becomes a proved and compiled policy gate enforced by a runtime hook.

[Walk through a real E2E run](docs/e2e-walkthrough.md): the input request,
execution diagram, and actual Claude Code and FreeHand results.

## 🔴 Is it safe?

This is an experiment, not an audited security tool. The local installer
downloads one checksum-verified binary, never reads or copies your
credentials, and only writes files inside this project directory. See
exactly what it does, what it does not do, and public CI logs proving it
runs clean on a fresh machine, in [docs/safety.md](docs/safety.md).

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
Read the exact file      -> records inspection
Write after inspection   -> allow once
Write again              -> deny until reinspection
```

## How

The skill supplies behavioral guidance. Before a guarded write, the hook calls `policy_gate` and returns an allow/deny decision. This E2E checks the selected write rule, not whether the model automatically selected a particular skill.

GitHub Actions proves and compiles the policy. Local E2E execution uses that compiled Linux artifact through Docker; ARM Macs use QEMU. It does not substitute a portable Python policy.

## Run the compiled-contract experiment in GitHub Actions

This CI-only path does not install Claude or require a model API key. GitHub Actions proves and compiles the Rattle policy, then smoke-tests the executable. The separate local hook replays below feed controlled tool events through the adapters.

1. Fork this repository.
2. Open the **Actions** tab in your fork and enable workflows if GitHub asks.
3. Select **Rattle skill policy proof**.
4. Click **Run workflow** on the `main` branch.
5. Open the completed run and inspect the safe-policy proof, unsafe-policy rejection, and compiled-gate smoke-test steps.
6. Download `rattle-verified-policy` from the **Artifacts** section.

After local setup, `scripts/e2e_compiled_hook.py` exercises these hook decisions with the compiled gate:

```text
before inspection: deny
after sibling Read: deny
after Glob listing: deny
after exact-file Read: allow
inspection consumed by ALLOW: deny reuse
after write: deny until re-inspection
```

The local hook test verifies the integration without a model session. Claude Code is one possible caller; FreeHand uses the same compiled gate through its own adapter.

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

For the input requests, execution diagram, and how to interpret the results,
see the [E2E experiment walkthrough](docs/e2e-walkthrough.md).

Before running it on your machine, see [what the installer does, what it does
not do, and public proof it runs clean on a fresh machine](docs/safety.md).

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

The launcher uses an isolated `.poc/freehand-home` profile containing the
`pre_bash` and `post_bash` hooks. Setup offers login in that same profile.
A plain `freehand login` uses a different profile; see the installation guide
for the exact login command. FreeHand stores experiment credentials locally
under the ignored `.poc/` directory.

The deterministic test is the reproducible baseline. The live model run is an
agent demonstration and may choose different commands, so its trace is not a
replacement for the deterministic check.

## CI workflow details

The workflow is `.github/workflows/rattle-skill-proof.yml`. It proves the Rattle policy, rejects the intentionally unsafe policy, smoke-tests the compiled gate with states `0` and `1`, and uploads `rattle-verified-policy`. The separate adapter regression workflow runs isolated hook/report tests without models. The walkthrough shows how to replay the adapters locally with the actual compiled artifact.

The artifact contains the compiled `policy_gate` executable and Rattle proof outputs.

## Limitations

The artifact is a Linux x86-64 executable; macOS and Windows use Docker rather than native execution. This POC enforces a selected rule for guarded actions, not every agent behavior. FreeHand supports only a small documented shell subset, and the Claude demo exposes only hooked file tools. State tracking, hook coverage, and hook-to-action races remain outside the Rattle function proof.
