#!/usr/bin/env python3
"""FreeHand pre_bash/post_bash adapter backed by the compiled Rattle gate.

FreeHand gives the hook the proposed bash command as JSON. This adapter keeps
inspection state per project and delegates the allow/deny decision to the
compiled policy through policy_gate_runner.py.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATE_NAME = ".poc/freehand-policy-state.json"
RUNNER = ROOT / "scripts" / "policy_gate_runner.py"

READ_RE = re.compile(r"^(?:cat|head|tail|sed|grep|rg|find|ls|pwd|git\s+(?:show|diff|status))\b")
WRITE_RE = re.compile(r"(?:>|>>|\b(?:tee|touch|rm|mv|cp|mkdir|perl\s+-i|sed\s+-i)\b)")


def state_path(cwd: pathlib.Path) -> pathlib.Path:
    return cwd / STATE_NAME


def load(cwd: pathlib.Path) -> set[str]:
    try:
        return set(json.loads(state_path(cwd).read_text()).get("paths", []))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return set()


def save(cwd: pathlib.Path, paths: set[str]) -> None:
    path = state_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"paths": sorted(paths)}, indent=2) + "\n")


def normalize_target(cwd: pathlib.Path, command: str) -> str:
    match = re.search(r"(?:>|>>|\b(?:cat|head|tail|sed|grep|rg|find|ls)\s+)([^\s|;&]+)", command)
    if not match:
        return str(cwd)
    value = match.group(1).strip("'\"")
    return str((cwd / value).resolve())


def is_inspected(cwd: pathlib.Path, target: str) -> bool:
    target_path = pathlib.Path(target)
    return any(target_path == pathlib.Path(item) or pathlib.Path(item) in target_path.parents for item in load(cwd))


def gate(cwd: pathlib.Path, state: str) -> bool:
    result = subprocess.run(
        [str(RUNNER), state],
        cwd=cwd,
        env={**os.environ, "RATTLE_POLICY_GATE": os.environ.get("RATTLE_POLICY_GATE", str(ROOT / ".poc" / "policy_gate")),
             "RATTLE_POLICY_ARTIFACT": os.environ.get("RATTLE_POLICY_ARTIFACT", str(ROOT / ".poc" / "policy_gate")),
             "RATTLE_POLICY_IMAGE": os.environ.get("RATTLE_POLICY_IMAGE", "rattle-policy-runtime:local")},
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and result.stdout.strip() == "allow"


def main() -> int:
    event = json.load(sys.stdin)
    cwd = pathlib.Path(event.get("cwd", os.getcwd())).resolve()
    command = str(event.get("command", ""))
    event_name = event.get("event", "")
    target = normalize_target(cwd, command)

    if event_name == "pre_bash" and WRITE_RE.search(command):
        if not is_inspected(cwd, target):
            print("Rattle policy denied: inspect the target before writing", file=sys.stderr)
            return 1
        if not gate(cwd, "1"):
            print("Rattle policy denied the write", file=sys.stderr)
            return 1
        return 0

    if event_name == "post_bash" and int(event.get("exit_code", 0)) == 0:
        paths = load(cwd)
        if READ_RE.search(command):
            paths.update({target, str(pathlib.Path(target).parent)})
        elif WRITE_RE.search(command):
            paths = {item for item in paths if item != target and item != str(pathlib.Path(target).parent)}
        save(cwd, paths)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
