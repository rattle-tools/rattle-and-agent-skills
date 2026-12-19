#!/usr/bin/env python3
"""Claude Code hook backed by the compiled Rattle write policy.

Inspection is tracked per path. A successful Read, Glob, or Grep records the
inspected path and its parent directory; a write invalidates that record.
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(os.environ.get("CLAUDE_PROJECT_DIR", pathlib.Path.cwd())).resolve()
STATE = ROOT / ".claude" / "policy-state" / "inspections.json"
GATE = pathlib.Path(os.environ.get("RATTLE_POLICY_GATE", ROOT / "bazel-bin/verified/policy_gate"))
INSPECT_TOOLS = {"Read", "Glob", "Grep"}
WRITE_TOOLS = {"Write", "Edit", "NotebookEdit"}


def decision(value, reason):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": value,
            "permissionDecisionReason": reason,
        }
    }))


def target_from_input(tool, tool_input):
    if tool == "NotebookEdit":
        return tool_input.get("notebook_path")
    if tool in {"Read", "Write", "Edit"}:
        return tool_input.get("file_path")
    if tool in {"Glob", "Grep"}:
        return tool_input.get("path") or "."
    return None


def resolve_target(value):
    if not value:
        return ROOT
    path = pathlib.Path(value)
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve(strict=False)


def load_paths():
    try:
        data = json.loads(STATE.read_text())
        return {pathlib.Path(item) for item in data.get("paths", [])}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return set()


def save_paths(paths):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"paths": sorted(str(path) for path in paths)}, indent=2) + "\n")


def successful_post_tool(event):
    response = event.get("tool_response")
    if isinstance(response, dict):
        if response.get("is_error") is True or response.get("error"):
            return False
    return True


def main():
    event = json.load(sys.stdin)
    event_name = event.get("hook_event_name", "")
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    target = resolve_target(target_from_input(tool, tool_input))

    if event_name == "PostToolUse" and successful_post_tool(event):
        paths = load_paths()
        if tool in INSPECT_TOOLS:
            paths.update({target, target.parent})
            save_paths(paths)
        elif tool in WRITE_TOOLS:
            paths = {path for path in paths if path != target and path != target.parent}
            save_paths(paths)
        return 0

    if event_name != "PreToolUse" or tool not in WRITE_TOOLS:
        return 0

    inspected = any(target == path or path in target.parents for path in load_paths())
    state = "1" if inspected else "0"
    if not GATE.is_file():
        decision("deny", f"Rattle policy gate not found at {GATE}; refusing closed")
        return 0

    result = subprocess.run([str(GATE), state], capture_output=True, text=True)
    if result.returncode == 0 and result.stdout.strip() == "allow":
        decision("allow", "Rattle proved that this target's directory was inspected before writing")
    else:
        decision("deny", "Rattle policy requires this target to be inspected before writing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
