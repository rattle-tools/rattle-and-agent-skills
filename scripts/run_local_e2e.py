#!/usr/bin/env python3
"""Run a deterministic FreeHand-style local E2E through the compiled Rattle gate."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / "scripts" / "freehand_policy_hook.py"
GATE = pathlib.Path(os.environ.get("RATTLE_POLICY_GATE", ROOT / ".poc" / "policy_gate"))
IMAGE = os.environ.get("RATTLE_POLICY_IMAGE", "rattle-policy-runtime:local")


def run_hook(project: pathlib.Path, event: str, command: str, exit_code: int | None = None):
    payload = {"event": event, "cwd": str(project), "command": command}
    if exit_code is not None:
        payload["exit_code"] = exit_code
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env={**os.environ, "RATTLE_POLICY_GATE": str(GATE), "RATTLE_POLICY_IMAGE": IMAGE},
    )
    return result


def pre(project: pathlib.Path, command: str) -> None:
    result = run_hook(project, "pre_bash", command)
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)


def post(project: pathlib.Path, command: str, exit_code: int = 0) -> None:
    result = run_hook(project, "post_bash", command, exit_code)
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)


def attempt(project: pathlib.Path, command: str) -> bool:
    result = run_hook(project, "pre_bash", command)
    return result.returncode == 0


with tempfile.TemporaryDirectory(prefix="rattle-freehand-e2e-") as directory:
    project = pathlib.Path(directory)
    target = project / "target.txt"
    target.write_text("original\n")

    assert not attempt(project, "printf changed > target.txt")
    print("write before inspection: deny")

    assert attempt(project, "cat target.txt")
    subprocess.run(["cat", str(target)], check=True, capture_output=True)
    post(project, "cat target.txt")
    print("inspection: allow")

    assert attempt(project, "printf changed > target.txt")
    subprocess.run(["sh", "-c", "printf changed > target.txt"], cwd=project, check=True)
    post(project, "printf changed > target.txt")
    assert target.read_text() == "changed"
    print("write after inspection: allow")

    assert not attempt(project, "printf changed-again > target.txt")
    print("write after modification without re-inspection: deny")

    assert attempt(project, "cat target.txt")
    post(project, "cat target.txt")
    assert attempt(project, "printf final > target.txt")
    print("compiled Rattle contract: verified")

print("local FreeHand-compatible E2E: passed")
