#!/usr/bin/env python3
"""Download and validate the published policy_gate release asset."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(os.environ.get("RATTLE_POLICY_DIR", ROOT / ".poc")).resolve()
RELEASE_URL = os.environ.get(
    "RATTLE_POLICY_RELEASE_URL",
    "https://github.com/rattle-tools/rattle-and-agent-skills/releases/download/v0.1.0/policy_gate-linux-x86_64",
)
EXPECTED_SHA256 = os.environ.get(
    "RATTLE_POLICY_SHA256",
    "4bd73b9ff8880f96f0cd443f78d8512cb332a229c01985157c4980bb451e29de",
)


def request(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "rattle-skill-local-e2e"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    binary = OUT / "policy_gate"
    content = request(RELEASE_URL)
    binary.write_bytes(content)
    binary.chmod(0o755)
    header = content[:20]
    if header[:4] != b"\x7fELF" or header[18:20] != b"\x3e\x00":
        binary.unlink(missing_ok=True)
        raise SystemExit(
            "The published policy_gate asset was not found or is not an ELF x86-64 executable. "
            "The project must publish policy_gate-linux-x86_64 as a GitHub Release asset first."
        )
    digest = hashlib.sha256(content).hexdigest()
    if digest != EXPECTED_SHA256:
        binary.unlink(missing_ok=True)
        raise SystemExit(
            f"Downloaded policy_gate checksum mismatch: expected {EXPECTED_SHA256}, got {digest}."
        )
    (OUT / "artifact.json").write_text(json.dumps({
        "url": RELEASE_URL,
        "sha256": digest,
        "format": "ELF x86-64 Linux executable",
    }, indent=2) + "\n")
    print(f"Downloaded published policy_gate")
    print(f"SHA-256: {digest}")
    print(f"Installed: {binary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
