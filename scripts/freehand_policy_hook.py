#!/usr/bin/env python3
"""FreeHand pre_bash/post_bash adapter backed by the compiled Rattle gate.

FreeHand gives the hook the proposed bash command as JSON. This adapter keeps
inspection state per project and delegates the allow/deny decision to the
compiled policy through policy_gate_runner.py. Command parsing is intentionally
conservative: unrecognized commands do not count as inspection.
"""
from __future__ import annotations

import json
import os
import pathlib
import shlex
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATE_NAME = ".poc/freehand-policy-state.json"
RUNNER = ROOT / "scripts" / "policy_gate_runner.py"
READ_COMMANDS = {"cat", "head", "tail", "sed", "grep", "rg", "find", "ls", "pwd"}
WRITE_COMMANDS = {"tee", "touch", "rm", "mv", "cp", "mkdir", "perl"}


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


def tokens(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        return []


def command_name(parts: list[str]) -> str:
    if not parts:
        return ""
    if parts[0] == "git" and len(parts) > 1:
        return f"git {parts[1]}"
    return pathlib.Path(parts[0]).name


def positional(parts: list[str]) -> list[str]:
    """Return non-option arguments, excluding a command's option values."""
    values: list[str] = []
    skip_next = False
    for part in parts:
        if skip_next:
            skip_next = False
            continue
        if part in {"-e", "--expression", "-f", "--file"}:
            skip_next = True
            continue
        if part.startswith("-") and part != "-":
            continue
        values.append(part)
    return values


def target_values(cwd: pathlib.Path, command: str) -> list[pathlib.Path]:
    parts = tokens(command)
    if not parts:
        return [cwd]
    name = command_name(parts)
    if name in {"pwd", "git status", "git diff", "git show"}:
        return [cwd]
    if ">" in parts or ">>" in parts:
        values = [parts[index + 1] for index, part in enumerate(parts[:-1]) if part in {">", ">>"}]
    elif name == "sed":
        values = positional(parts[1:])[1:]
    elif name in {"grep", "rg"}:
        values = positional(parts[1:])[1:]
    elif name in {"head", "tail", "cat", "find", "ls"}:
        values = positional(parts[1:])
    elif name in WRITE_COMMANDS:
        values = positional(parts[1:])[-1:]
    else:
        values = []
    if not values:
        return [cwd]
    result = []
    for value in values:
        path = pathlib.Path(value)
        if not path.is_absolute():
            path = cwd / path
        result.append(path.resolve(strict=False))
    return result


def is_read(command: str) -> bool:
    name = command_name(tokens(command))
    return name in READ_COMMANDS or name in {"git status", "git diff", "git show"}


def is_write(command: str) -> bool:
    parts = tokens(command)
    return any(part in {">", ">>"} for part in parts) or command_name(parts) in WRITE_COMMANDS or (
        command_name(parts) == "sed" and "-i" in parts
    ) or "2>" in command


def is_inspected(cwd: pathlib.Path, target: pathlib.Path) -> bool:
    return any(target == pathlib.Path(item) or pathlib.Path(item) in target.parents for item in load(cwd))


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
    targets = target_values(cwd, command)

    if event_name == "pre_bash" and is_write(command):
        if not all(is_inspected(cwd, target) for target in targets):
            print("Rattle policy denied: inspect every write target before writing", file=sys.stderr)
            return 1
        if not gate(cwd, "1"):
            print("Rattle policy denied the write", file=sys.stderr)
            return 1
        return 0

    if event_name == "post_bash" and int(event.get("exit_code", 0)) == 0:
        paths = load(cwd)
        if is_write(command):
            written = {str(target) for target in targets}
            written_parents = {str(target.parent) for target in targets}
            paths = {item for item in paths if item not in written and item not in written_parents}
        elif is_read(command):
            for target in targets:
                paths.update({str(target), str(target.parent)})
        save(cwd, paths)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
