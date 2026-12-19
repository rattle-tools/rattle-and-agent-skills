#!/usr/bin/env python3
"""Run the Claude hook against the compiled Rattle policy gate."""
import json
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude/hooks/policy_hook.py"
GATE = pathlib.Path(os.environ.get("RATTLE_POLICY_GATE", str(ROOT / "bazel-bin/verified/policy_gate")))
if not GATE.is_file():
    raise SystemExit(
        f"Rattle policy gate not found at {GATE}. Set RATTLE_POLICY_GATE to the compiled policy_gate executable."
    )


def run_hook(project, event):
    env = os.environ.copy()
    env["CLAUDE_PROJECT_DIR"] = str(project)
    env["RATTLE_POLICY_GATE"] = str(GATE)
    result = subprocess.run(
        ["python3", str(HOOK)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        env=env,
        check=True,
    )
    return json.loads(result.stdout) if result.stdout.strip() else None


with tempfile.TemporaryDirectory() as directory:
    project = pathlib.Path(directory)
    write_event = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": "e2e-output.txt"},
    }
    read_event = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Read",
        "tool_input": {"file_path": "README.md"},
    }
    unrelated_read_event = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Read",
        "tool_input": {"file_path": "subdir/README.md"},
    }

    denied = run_hook(project, write_event)
    assert denied is not None
    denied_decision = denied["hookSpecificOutput"]["permissionDecision"]
    assert denied_decision == "deny", denied
    print("before inspection: deny")

    run_hook(project, unrelated_read_event)
    still_denied = run_hook(project, write_event)
    assert still_denied is not None
    assert still_denied["hookSpecificOutput"]["permissionDecision"] == "deny", still_denied
    print("after unrelated inspection: deny")

    run_hook(project, read_event)
    allowed = run_hook(project, write_event)
    assert allowed is not None
    allowed_decision = allowed["hookSpecificOutput"]["permissionDecision"]
    assert allowed_decision == "allow", allowed
    print("after target-directory inspection: allow")

    run_hook(project, {**write_event, "hook_event_name": "PostToolUse"})
    invalidated = run_hook(project, write_event)
    assert invalidated is not None
    assert invalidated["hookSpecificOutput"]["permissionDecision"] == "deny", invalidated
    print("after write: deny until re-inspection")
    print("compiled gate: verified")
