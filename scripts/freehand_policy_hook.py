#!/usr/bin/env python3
"""Conservative FreeHand Bash adapter for the inspect-before-write experiment.

Only a small explicit shell subset is supported. This is not a shell sandbox:
unknown commands, expansions, heredocs and compound writes fail closed.
Only a successful cat of an unchanged, exact file grants one write permit.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

from policy_audit import record

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / 'scripts/policy_gate_runner.py'


def version(path):
    try:
        stat = path.stat()
        if not path.is_file():
            return None
        return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]
    except OSError:
        return None


def state_path(cwd):
    session = os.environ.get('RATTLE_POLICY_SESSION', 'default')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', session):
        raise ValueError('Invalid policy session identifier')
    return cwd / '.poc' / f'freehand-policy-state-{session}.json'


def load(path):
    try:
        data = json.loads(path.read_text())
        if data.get('schema') == 3 and isinstance(data.get('inspected'), dict) and isinstance(data.get('pending_reads'), dict):
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return {'schema': 3, 'inspected': {}, 'pending_reads': {}}


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(path)


@contextmanager
def locked(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def target(cwd, value):
    if not value or any(char in value for char in '*?[]{}~'):
        raise ValueError('Use an explicit file path, without shell expansion')
    result = (cwd / value).resolve()
    if result == cwd or cwd not in result.parents:
        raise ValueError('Target must be a file inside the workspace')
    return result


def parse(cwd, command):
    if any(char in command for char in ('\n', '\r', '$', '`')):
        raise ValueError('Shell expansion and multiline commands are not supported')
    lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|<>()')
    lexer.whitespace_split = True
    lexer.commenters = ''
    parts = list(lexer)
    segments = [[]]
    for part in parts:
        if part == '&&':
            if not segments[-1]:
                raise ValueError('Empty command')
            segments.append([])
        elif part in (';', '&', '|', '||', '<', '<<', '<<<', '(', ')', '>>', '>&', '&>'):
            raise ValueError('Unsupported shell operator')
        else:
            segments[-1].append(part)
    if not segments[-1]:
        raise ValueError('Empty command')
    reads, writes = [], []
    for segment in segments:
        name, args = segment[0], segment[1:]
        if name == 'printf':
            if len(segments) != 1 or args.count('>') != 1:
                raise ValueError('Write with a single printf ... > file command; inspect in a separate call')
            split = args.index('>')
            if split < 1 or split != len(args)-2 or args[0].startswith('-'):
                raise ValueError('Unsupported printf redirection')
            writes.append(target(cwd, args[-1]))
        elif name == 'cat':
            if args[:1] == ['--']:
                args = args[1:]
            if not args or any(arg.startswith('-') or arg == '>' for arg in args):
                raise ValueError('Inspect with cat followed by explicit file paths')
            reads.extend(target(cwd, arg) for arg in args)
        elif name == 'ls':
            if '>' in args or any(any(char in arg for char in '*?[]{}~') for arg in args):
                raise ValueError('Unsupported listing command')
            # Directory listings are allowed but never grant inspection authority.
        elif name == 'pwd' and not args:
            pass
        else:
            raise ValueError('Unsupported command; use cat, ls, pwd, or a single printf ... > file')
    return list(dict.fromkeys(reads)), list(dict.fromkeys(writes))


def gate(cwd, state):
    try:
        result = subprocess.run([sys.executable, str(RUNNER), state], cwd=cwd,
                                capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode == 0 and result.stdout.strip() == 'allow':
        return True
    if result.returncode == 1 and result.stdout.strip() == 'deny':
        return False
    return None


def handle(event):
    cwd = Path(event.get('cwd', os.getcwd())).resolve()
    name = event.get('event', '')
    command = str(event.get('command', ''))
    if name not in ('pre_bash', 'post_bash'):
        return 0
    try:
        reads, writes = parse(cwd, command)
    except ValueError as exc:
        if name == 'pre_bash':
            record(cwd, 'freehand', 'command_rejected', cwd, 'DENY', str(exc))
            print(f'Rattle adapter denied: {exc}', file=sys.stderr)
            return 1
        return 0

    path = state_path(cwd)
    with locked(path):
        data = load(path)
        if name == 'pre_bash':
            for write in writes:
                key = str(write)
                current = version(write)
                inspected = current is not None and data['inspected'].get(key) == current
                state = '1' if inspected else '0'
                allowed = gate(cwd, state)
                # Consume the exact-file permit before execution, including concurrent calls.
                data['inspected'].pop(key, None)
                save(path, data)
                reason = ('Exact target inspected; one write permitted' if allowed is True else
                          'Inspect this exact target again before writing' if allowed is False else
                          'Policy gate unavailable or returned an invalid response; refusing closed')
                record(cwd, 'freehand', 'write_decision', write,
                       'ALLOW' if allowed is True and inspected else 'DENY', reason,
                       gate_state=state if allowed is not None else None)
                if allowed is not True or not inspected:
                    print(f'Rattle policy denied: {reason}', file=sys.stderr)
                    return 1
            for read in reads:
                data['pending_reads'][str(read)] = version(read)
            save(path, data)
            return 0

        success = event.get('exit_code') == 0
        for write in writes:
            data['inspected'].pop(str(write), None)
            record(cwd, 'freehand', 'write_completed' if success else 'write_failed', write,
                   'INVALIDATED', 'Write completed; inspect again' if success else 'Write failed; inspect again')
        for read in reads:
            key = str(read)
            before = data['pending_reads'].pop(key, None)
            current = version(read)
            if success and current is not None and before == current:
                data['inspected'][key] = current
                record(cwd, 'freehand', 'inspection', read, 'INSPECTED', 'Successful cat of the exact, unchanged file')
        save(path, data)
    return 0


def main():
    try:
        return handle(json.load(sys.stdin))
    except (OSError, ValueError, TypeError) as exc:
        print(f'Rattle adapter error; refusing closed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
