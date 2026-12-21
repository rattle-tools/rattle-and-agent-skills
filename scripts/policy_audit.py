#!/usr/bin/env python3
"""Local policy receipts. Never record prompts, shell commands, or file contents."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path


def record(root, runtime, event, target, decision, reason, gate_state=None):
    root = Path(root).resolve()
    target = Path(target).resolve()
    try:
        display = str(target.relative_to(root))
    except ValueError:
        display = '[outside workspace]'
    row = {
        'time': datetime.now(timezone.utc).isoformat(),
        'runtime': runtime, 'event': event, 'target': display,
        'decision': decision, 'reason': reason,
    }
    if gate_state is not None:
        row['gate_state'] = str(gate_state)
    audit = Path(os.environ.get('RATTLE_POLICY_AUDIT', root / '.poc/policy-audit.jsonl'))
    audit.parent.mkdir(parents=True, exist_ok=True)
    # Append each small JSON record in one OS write; hooks can run concurrently.
    fd = os.open(audit, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        os.write(fd, (json.dumps(row) + '\n').encode())
    finally:
        os.close(fd)
