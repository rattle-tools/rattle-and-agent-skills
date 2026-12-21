#!/usr/bin/env python3
"""Exercise the Claude hook with the configured compiled gate, without a model.

Requires the shared audit helper. RATTLE_POLICY_GATE may name the Docker gate
runner on hosts that cannot execute the published Linux artifact directly.
"""
from collections import Counter
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude/hooks/policy_hook.py"
GATE = pathlib.Path(os.environ.get("RATTLE_POLICY_GATE", str(ROOT / "bazel-bin/verified/policy_gate"))).resolve()
HELPER = ROOT / "scripts/policy_audit.py"
if not GATE.is_file():
    raise SystemExit(f"Rattle policy gate not found: {GATE}. Set RATTLE_POLICY_GATE to the compiled gate or Docker runner.")
if not HELPER.is_file():
    raise SystemExit(f"Shared policy audit helper not found: {HELPER}")


def run_hook(env, event):
    result = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event),
                            text=True, capture_output=True, env=env, check=True, timeout=30)
    if result.stderr.strip():
        raise AssertionError(result.stderr)
    return json.loads(result.stdout) if result.stdout.strip() else None


def assert_decision(env, event, expected):
    output = run_hook(env, event)
    assert output and output["hookSpecificOutput"]["permissionDecision"] == expected, output


def read_event(target):
    return {"hook_event_name": "PostToolUse", "tool_name": "Read",
            "tool_input": {"file_path": str(target)},
            "tool_response": {"type": "text", "file": {
                "filePath": str(target), "content": target.read_text(),
                "numLines": 1, "startLine": 1, "totalLines": 1}}}


with tempfile.TemporaryDirectory() as directory:
    project = pathlib.Path(directory).resolve()
    (project / "scripts").mkdir()
    shutil.copyfile(HELPER, project / "scripts/policy_audit.py")
    audit_path = project / ".poc/e2e-audit.jsonl"
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project),
           "RATTLE_POLICY_GATE": str(GATE), "RATTLE_POLICY_SESSION": "e2e-" + uuid.uuid4().hex,
           "RATTLE_POLICY_AUDIT": str(audit_path)}
    target = project / "e2e-output.txt"
    target.write_text("before\n")
    sibling = project / "README.md"
    sibling.write_text("unrelated\n")
    write_event = {"hook_event_name": "PreToolUse", "tool_name": "Write",
                   "tool_input": {"file_path": str(target)}}

    assert_decision(env, write_event, "deny")
    print("before inspection: deny")
    run_hook(env, read_event(sibling))
    assert_decision(env, write_event, "deny")
    print("after sibling Read: deny")
    run_hook(env, {"hook_event_name": "PostToolUse", "tool_name": "Glob",
                   "tool_input": {"path": str(project), "pattern": "*"},
                   "tool_response": {"filenames": [str(target)]}})
    assert_decision(env, write_event, "deny")
    print("after Glob listing: deny")

    run_hook(env, read_event(target))
    assert_decision(env, write_event, "allow")
    print("after exact-file Read: allow")
    assert_decision(env, write_event, "deny")
    print("inspection consumed by ALLOW: deny reuse")
    target.write_text("after\n")
    run_hook(env, {**write_event, "hook_event_name": "PostToolUse",
                   "tool_response": {"type": "update", "filePath": str(target)}})
    assert_decision(env, write_event, "deny")
    print("after write: deny until re-inspection")

    run_hook(env, read_event(target))
    target.write_text("external change\n")
    assert_decision(env, write_event, "deny")
    print("after external target change: deny")

    rows = [json.loads(line) for line in audit_path.read_text().splitlines()]
    target_rows = [row for row in rows if row["target"] == target.name]
    allows = [row for row in target_rows if row["event"] == "write_decision" and row["decision"] == "ALLOW"]
    assert len(allows) == 1 and allows[0].get("gate_state") == "1", rows
    assert any(row["event"] == "write_decision" and row.get("gate_state") == "0" for row in target_rows), rows
    assert any(row["event"] == "inspection" and row["decision"] == "INSPECTED" for row in target_rows), rows
    assert any(row["event"] == "write_completed" for row in target_rows), rows
    assert any(row["event"] == "inspection_invalidated" for row in target_rows), rows
    counts = Counter(row["event"] for row in target_rows)
    print("audit receipts: " + ", ".join(f"{event}={count}" for event, count in sorted(counts.items())))
    print("exact target ALLOW: gate_state=1; uninspected DENY: gate_state=0")
    print(f"configured gate exercised: {GATE}")
