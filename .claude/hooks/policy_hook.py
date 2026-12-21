#!/usr/bin/env python3
"""Exact-file, session-scoped inspection adapter for the compiled write gate.

Stat versions are a POC freshness check, not protection against hostile local
state edits or the race between a hook returning and Claude performing a write.
"""
from contextlib import contextmanager
import json
import os
import pathlib
import re
import stat
import subprocess
import sys

ROOT = pathlib.Path(os.environ.get("CLAUDE_PROJECT_DIR", pathlib.Path.cwd())).resolve()
GATE = pathlib.Path(os.environ.get("RATTLE_POLICY_GATE", ROOT / "bazel-bin/verified/policy_gate"))
WRITE_TOOLS = {"Write", "Edit", "NotebookEdit"}
sys.path.insert(0, str(ROOT / "scripts"))


def audit(event, target, decision, reason, gate_state=None):
    # Import lazily so missing/broken audit infrastructure can deny writes in JSON.
    from policy_audit import record
    record(ROOT, "claude", event, target, decision, reason, gate_state=gate_state)


def decision(value, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": value,
        "permissionDecisionReason": reason,
    }}))


def resolve_target(tool, tool_input):
    if not isinstance(tool_input, dict):
        raise ValueError("invalid tool input")
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    value = tool_input.get(key)
    if not isinstance(value, str) or not value or "\0" in value:
        raise ValueError("missing or invalid target")
    path = pathlib.Path(value)
    target = (path if path.is_absolute() else ROOT / path).resolve()
    if not target.is_relative_to(ROOT):
        raise ValueError("target is outside project")
    return target


def session_state(event):
    token = os.environ.get("RATTLE_POLICY_SESSION", event.get("session_id", "legacy"))
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", token):
        raise ValueError("invalid policy session token")
    return ROOT / ".claude/policy-state" / ("inspections-" + token + ".json")


def version(target):
    info = target.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("target is not a regular file")
    return [info.st_mtime_ns, info.st_size, info.st_ino, info.st_ctime_ns]


def load_files(state):
    try:
        data = json.loads(state.read_text())
        if data.get("schema") == 2 and isinstance(data.get("files"), dict):
            return data["files"]
    except (FileNotFoundError, json.JSONDecodeError, AttributeError):
        pass
    return {}  # Never migrate paths-only authority.


def save_files(state, files):
    # All callers hold the separate lock across load, gate, and consumption.
    state.write_text(json.dumps({"schema": 2, "files": files}) + "\n")


def successful_post_tool(event):
    response = event.get("tool_response")
    if not isinstance(response, dict) or not response:
        return False
    if response.get("is_error") or response.get("error"):
        return False
    if event.get("tool_name") == "Read":
        file = response.get("file")
        # Supported Claude text Read shape; unknown response types fail closed.
        return (response.get("type") == "text" and isinstance(file, dict)
                and isinstance(file.get("content"), str))
    return True


def handle(event, target, state):
    tool = event.get("tool_name")
    files = load_files(state)
    key = str(target)
    if event.get("hook_event_name") == "PostToolUse":
        if not successful_post_tool(event):
            return
        if tool == "Read":
            reported = event["tool_response"]["file"].get("filePath")
            if resolve_target("Read", {"file_path": reported}) != target:
                raise ValueError("Read response target mismatch")
            files[key] = version(target)
            save_files(state, files)
            try:
                audit("inspection", target, "INSPECTED", "successful exact-file Read")
            except Exception:
                files.pop(key, None)
                save_files(state, files)
                raise
        elif tool in WRITE_TOOLS:
            files.pop(key, None)
            save_files(state, files)
            audit("write_completed", target, "ALLOW", "successful write reported by Claude")
            audit("inspection_invalidated", target, "INVALIDATED", "write requires re-inspection")
        return

    try:
        current = version(target)
    except (OSError, ValueError):
        current = None
    inspected = current is not None and files.get(key) == current
    if key in files and not inspected:
        files.pop(key)
        save_files(state, files)
        audit("inspection_invalidated", target, "INVALIDATED", "target version changed or unavailable")
    gate_state = "1" if inspected else "0"
    try:
        command = [sys.executable, str(GATE), gate_state] if GATE.suffix == '.py' else [str(GATE), gate_state]
        result = subprocess.run(command, capture_output=True,
                                text=True, timeout=30)
    except subprocess.TimeoutExpired:
        audit("write_decision", target, "DENY", "gate unavailable: timed out")
        decision("deny", "Rattle policy gate unavailable: timed out; refusing closed")
        return
    except OSError:
        audit("write_decision", target, "DENY", "gate unavailable: cannot execute")
        decision("deny", "Rattle policy gate unavailable: cannot execute; refusing closed")
        return
    output = result.stdout.strip()
    if result.returncode == 0 and output == "allow" and inspected:
        # Consume under lock before ALLOW; concurrent writes cannot reuse inspection.
        files.pop(key, None)
        save_files(state, files)
        audit("write_decision", target, "ALLOW", "gate allowed inspected exact-file version", gate_state)
        audit("inspection_invalidated", target, "INVALIDATED", "inspection consumed by write permission")
        decision("allow", "Rattle gate allowed this inspected exact-file version")
    elif result.returncode == 1 and output == "deny":
        audit("write_decision", target, "DENY", "compiled gate denied write", gate_state)
        decision("deny", "Rattle compiled gate denied write: inspect this exact file first")
    else:
        audit("write_decision", target, "DENY", "gate unavailable: invalid result")
        decision("deny", "Rattle policy gate unavailable: invalid result; refusing closed")


@contextmanager
def locked_state(state):
    with state.with_suffix('.lock').open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            if lock.seek(0, os.SEEK_END) == 0:
                lock.write(b'\0')
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


def main():
    target = ROOT
    pre_write = True  # Malformed input cannot turn into a permissive hook failure.
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise ValueError("invalid hook event")
        tool = event.get("tool_name")
        phase = event.get("hook_event_name")
        pre_write = phase == "PreToolUse" and tool in WRITE_TOOLS
        if not pre_write and not (phase == "PostToolUse" and tool in WRITE_TOOLS | {"Read"}):
            return 0
        target = resolve_target(tool, event.get("tool_input"))
        state = session_state(event)
        state.parent.mkdir(parents=True, exist_ok=True)
        with locked_state(state):
            handle(event, target, state)
    except Exception as error:
        # Hook crashes are not a permission barrier: always return an explicit DENY.
        if pre_write:
            reason = "Rattle policy adapter unavailable or invalid input: " + type(error).__name__
            try:
                audit("write_decision", target, "DENY", reason)
            except Exception:
                pass
            decision("deny", reason + "; refusing closed")
        else:
            print("Rattle inspection not recorded: " + type(error).__name__, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
