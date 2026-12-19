# Rattle + Agent Skills proof of concept

This project connects a formally verified Rattle policy to a Claude Code skill and hook.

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

## One-command setup

From the repository root, run:

```sh
bash scripts/setup_poc.sh
```

The command checks Python, installs Claude Code with npm if it is missing, creates the local experiment state, and prepares the runnable Claude experiment.

## Start the experiment

After setup, run:

```sh
./scripts/run_claude_poc.sh
```

The step-by-step guide explains the prompt, hook flow, expected denial, successful retry, and the compiled CI proof:

[Step-by-step E2E experiment](docs/claude-cli-e2e.md)

## CI proof and artifact

The workflow is `.github/workflows/rattle-skill-proof.yml`. It proves the Rattle policy, rejects the intentionally unsafe policy, tests the compiled gate with states `0` and `1`, runs the Claude hook E2E harness, and uploads `rattle-verified-policy`.

The artifact contains the compiled `policy_gate` executable and Rattle proof outputs. Download it from the successful workflow run's **Artifacts** section.

## Limitations

The artifact is a Linux x86-64 executable. Native execution on Apple Silicon is not supported by this POC. The local helper therefore demonstrates Claude Code and the hook with a portable reference gate; the GitHub Actions test is the evidence for the compiled Rattle gate.
