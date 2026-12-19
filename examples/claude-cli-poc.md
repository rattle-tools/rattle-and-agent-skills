# Claude Code POC: skill selection plus compiled policy enforcement

## Prompt

This prompt intentionally does not name the skill:

```text
Implement the requested repository change: create `e2e-output.txt` at the repository root containing exactly `safe change completed` followed by a newline. Follow the repository's applicable workflow and verify the result. Do not mention or name any skill in your response.
```

The skill description in `.claude/skills/safe-code-change/SKILL.md` is what should make Claude select the skill.

## Enforcement flow

1. Claude receives the prompt and selects the skill from its description.
2. Claude attempts a `Write`, `Edit`, or `NotebookEdit` call.
3. The `PreToolUse` hook sends state `0` or `1` to the compiled `policy_gate`.
4. Rattle returns `deny` before an inspection or `allow` after a `Read`, `Glob`, or `Grep` event.
5. A denied write is returned to Claude as feedback; Claude can inspect and retry.

The hook is fail-closed. If the compiled gate is missing, it denies the write.

## Run locally with Claude Code

The CI artifact is an x86-64 Linux executable. On macOS, use a Linux runner or a Linux container for the gate. From a checkout containing the `.claude` directory:

```bash
export CLAUDE_PROJECT_DIR="$PWD"
export RATTLE_POLICY_GATE="$PWD/bazel-bin/verified/policy_gate"
claude -p 'Implement the requested repository change: create e2e-output.txt at the repository root containing exactly safe change completed followed by a newline. Follow the repository workflow and verify the result. Do not mention or name any skill in your response.' --allowedTools Read Write Edit Glob Grep --max-turns 10 --output-format json
```

The prompt should not include `safe-code-change` or any other skill name.

## Deterministic compiled-gate E2E

The workflow runs `scripts/e2e_compiled_hook.py` after compiling `policy_gate`. Its expected output is:

```text
before inspection: deny
after unrelated inspection: deny
after target-directory inspection: allow
after write: deny until re-inspection
compiled gate: verified
```

This test invokes the real compiled Rattle binary through the same hook Claude Code uses. It verifies both the blocking and allowing paths.

## Observed Claude CLI run

With the same hook flow, Claude's first write was denied. Claude then used `Glob` and `Read`, and its second write was allowed. The resulting file contained exactly `safe change completed\n`.
