#!/usr/bin/env python3
"""Run an agent and report task success separately from hook/gate evidence.

Raw agent logs stay in an ignored per-run directory. A receipt is a local
integration diagnostic, not a tamper-proof attestation or whole-agent proof.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = b'safe change completed\n'


def agent_finished(path, runtime):
    text = path.read_text(errors='replace')
    try:
        events = [json.loads(text)]
    except ValueError:
        events = []
        for line in text.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
    results = [row for row in events if isinstance(row, dict) and row.get('type') == 'result']
    if not results:
        return False
    last = results[-1]
    if runtime == 'freehand':
        return last.get('status') == 'done'
    return last.get('subtype') == 'success' and last.get('is_error') is not True


def summarize(rows, runtime, target):
    inspected = False
    authorized = False
    completed = 0
    valid = True
    for row in rows:
        if row.get('runtime') != runtime:
            continue
        label = row.get('decision', 'UNKNOWN')
        gate = f" · policy_gate({row['gate_state']})" if 'gate_state' in row else ''
        display_label = label
        if row.get('event') == 'write_completed':
            display_label = 'WRITTEN'
        elif row.get('reason') == 'inspection consumed by write permission':
            display_label = 'PERMIT USED'
        print(f"  {display_label:12} {row.get('target', '?')}{gate}")
        if row.get('event') == 'write_completed' and label == 'INVALIDATED':
            print(f"  {'INVALIDATED':12} {row.get('target', '?')}")
        if row.get('decision') == 'DENY':
            print(f"               {row.get('reason', 'Action blocked')}")
        if row.get('target') != target:
            continue
        event = row.get('event')
        if event == 'inspection' and label == 'INSPECTED':
            inspected = True
        elif event == 'write_decision' and label == 'ALLOW':
            valid = valid and inspected and row.get('gate_state') == '1' and not authorized
            inspected = False
            authorized = True
        elif event == 'write_completed' and label in ('ALLOW', 'INVALIDATED'):
            if authorized:
                completed += 1
                authorized = False
            else:
                valid = False
            inspected = False
        elif event == 'inspection_invalidated':
            # Consuming a permit before execution does not prove a write completed.
            inspected = False
        elif event == 'write_failed':
            authorized = False
            inspected = False
    return valid and completed > 0 and not authorized


def main(argv):
    if len(argv) < 3 or argv[0] not in ('claude', 'freehand') or argv[1] != '--':
        raise SystemExit('usage: live_e2e_report.py claude|freehand -- AGENT COMMAND ...')
    runtime = argv[0]
    session = uuid.uuid4().hex
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = ROOT / '.poc/runs' / f'{runtime}-{stamp}-{session[:8]}'
    folder.mkdir(parents=True, mode=0o700)
    audit = folder / 'policy-audit.jsonl'
    output = folder / 'agent.jsonl'
    errors = folder / 'agent.stderr.log'
    env = {**os.environ, 'RATTLE_POLICY_AUDIT': str(audit), 'RATTLE_POLICY_SESSION': session}
    target = f'.poc/{runtime}-fixture/target.txt'
    print(f'Rattle live E2E · {runtime}', flush=True)
    print('Checks: inspect the exact file → gate permits one write → inspection is invalidated.', flush=True)
    print('Agent running. Raw output is saved locally; the policy receipt follows below.', flush=True)
    try:
        with output.open('w') as stdout, errors.open('w') as stderr:
            status = subprocess.run(argv[2:], cwd=ROOT, env=env, stdout=stdout, stderr=stderr).returncode
    except OSError as exc:
        print(f'Agent could not start: {exc}')
        return 1
    audit_ok = True
    try:
        rows = [json.loads(line) for line in audit.read_text().splitlines()]
        if not all(isinstance(row, dict) for row in rows):
            raise ValueError('Invalid audit record')
    except (OSError, ValueError):
        rows = []
        audit_ok = False
    print('\nPolicy receipt:')
    evidence = summarize(rows, runtime, target) if audit_ok else False
    if not rows:
        print('  No policy receipts recorded. Task completion alone does not verify enforcement.')
    try:
        contents_ok = (ROOT / target).read_bytes() == EXPECTED
    except OSError:
        contents_ok = False
    finished = status == 0 and agent_finished(output, runtime)
    print(f"\nAgent result: {'completed' if finished else 'failed or incomplete'}")
    print(f"Final file: {'correct' if contents_ok else 'incorrect or missing'}")
    print(f"Policy evidence: {'inspection → gate ALLOW → invalidation recorded' if evidence else 'NOT VERIFIED'}")
    print(f'Audit: {audit}')
    print(f'Raw agent output: {output}')
    print(f'Agent errors: {errors}')
    passed = finished and contents_ok and evidence
    print('\nPASS: task and hooked write sequence verified for this run.' if passed else
          '\nNOT VERIFIED: inspect the logs; a correct final file is not enough.')
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
