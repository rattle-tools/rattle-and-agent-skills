#!/usr/bin/env python3
"""Run the published Linux Rattle gate through the local Docker runtime."""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
GATE = pathlib.Path(os.environ.get("RATTLE_POLICY_ARTIFACT", ROOT / ".poc" / "policy_gate")).resolve()
IMAGE = os.environ.get("RATTLE_POLICY_IMAGE", "rattle-policy-runtime:local")

if len(sys.argv) != 2 or sys.argv[1] not in {"0", "1"}:
    raise SystemExit("usage: policy_gate_runner.py 0|1")
if not GATE.is_file():
    raise SystemExit(f"compiled policy_gate not found: {GATE}")

command = [
    "docker", "run", "--rm",
    "--mount", f"type=bind,source={GATE},target=/policy_gate,readonly",
    IMAGE, sys.argv[1],
]
raise SystemExit(subprocess.run(command).returncode)
