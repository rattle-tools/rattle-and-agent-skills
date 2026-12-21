#!/usr/bin/env python3
"""Offline subprocess tests with a logging gate executable (not a proof check).

Copy the real shared audit helper when available; the labeled fallback double
covers only its interface. No Claude credentials, model calls, or network.
"""
import json
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HOOK = Path(__file__).resolve().parents[1] / '.claude/hooks/policy_hook.py'
AUDIT_STUB = '''import json, os
from pathlib import Path
def record(root, runtime, event, target, decision, reason, gate_state=None):
    try:
        display = str(target.resolve().relative_to(root.resolve()))
    except ValueError:
        display = '[outside workspace]'
    row = dict(runtime=runtime, event=event, target=display, decision=decision, reason=reason)
    if gate_state is not None:
        row['gate_state'] = gate_state
    path = Path(os.environ.get('RATTLE_POLICY_AUDIT', root / '.poc/policy-audit.jsonl'))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as stream:
        stream.write(json.dumps(row) + '\\n')
'''


class ClaudePolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'scripts').mkdir()
        helper = HOOK.parents[2] / 'scripts/policy_audit.py'
        if not helper.is_file():
            helper = Path('/tmp/rattle-policy-enforcement-audit/scripts/policy_audit.py')
        # Prefer the real helper; standalone checkouts use the labeled double.
        (self.root / 'scripts/policy_audit.py').write_text(
            helper.read_text() if helper.is_file() else AUDIT_STUB)
        self.target = self.root / 'target.txt'
        self.target.write_text('before\n')
        self.sibling = self.root / 'sibling.txt'
        self.sibling.write_text('sibling\n')
        self.gate = self.root / 'gate'
        self.gate.write_text('#!' + sys.executable + '\nimport os, sys\n'
                             "with open(os.environ['GATE_LOG'], 'a') as f: f.write(sys.argv[1] + '\\n')\n"
                             "print('allow' if sys.argv[1] == '1' else 'deny')\n"
                             "sys.exit(0 if sys.argv[1] == '1' else 1)\n")
        self.gate.chmod(0o755)
        self.env = {**os.environ, 'CLAUDE_PROJECT_DIR': str(self.root),
                    'RATTLE_POLICY_GATE': str(self.gate), 'RATTLE_POLICY_SESSION': 'session-A',
                    'GATE_LOG': str(self.root / 'gate.log')}
        self.env.pop('RATTLE_POLICY_AUDIT', None)

    def hook(self, tool='Write', target='target.txt', phase='PreToolUse', response=None, **extra):
        event = dict(hook_event_name=phase, tool_name=tool,
                     tool_input={'notebook_path' if tool == 'NotebookEdit' else 'file_path': target})
        if response is not None:
            event['tool_response'] = response
        event.update(extra)
        result = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event),
                                capture_output=True, text=True, env=self.env, check=True)
        return json.loads(result.stdout)['hookSpecificOutput'] if result.stdout.strip() else None

    def read(self, target='target.txt', **kwargs):
        return self.hook('Read', target, 'PostToolUse',
                         {'type': 'text', 'file': {'filePath': str(self.root / target),
                          'content': 'before\n', 'numLines': 1, 'startLine': 1, 'totalLines': 1}}, **kwargs)

    def assert_decision(self, expected, **kwargs):
        result = self.hook(**kwargs)
        self.assertEqual(result['permissionDecision'], expected, result)
        return result

    def gate_calls(self):
        path = self.root / 'gate.log'
        return path.read_text().splitlines() if path.exists() else []

    def audit(self):
        path = self.root / '.poc/policy-audit.jsonl'
        return [json.loads(line) for line in path.read_text().splitlines()]

    def test_advertised_e2e_script_uses_exact_file_read_and_receipts(self):
        scripts = self.root / 'scripts'
        e2e = scripts / 'e2e_compiled_hook.py'
        e2e.write_text((HOOK.parents[2] / 'scripts/e2e_compiled_hook.py').read_text())
        copied_hook = self.root / '.claude/hooks/policy_hook.py'
        copied_hook.parent.mkdir(parents=True)
        copied_hook.write_text(HOOK.read_text())
        result = subprocess.run([sys.executable, str(e2e)], env=self.env,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('after exact-file Read: allow', result.stdout)
        self.assertIn('audit receipts:', result.stdout)
        self.assertIn('gate_state=1', result.stdout)

    def test_concurrent_write_permissions_consume_inspection_once(self):
        self.read()
        with ThreadPoolExecutor(max_workers=8) as pool:
            decisions = list(pool.map(lambda _: self.hook()['permissionDecision'], range(8)))
        self.assertEqual(decisions.count('allow'), 1)
        self.assertEqual(decisions.count('deny'), 7)
        self.assertEqual(self.gate_calls().count('1'), 1)
        self.assertEqual(self.gate_calls().count('0'), 7)

    def test_edit_and_notebook_edit_use_gate_and_consume_inspection(self):
        for tool in ['Edit', 'NotebookEdit']:
            self.read()
            self.assert_decision('allow', tool=tool)
            self.assert_decision('deny', tool=tool)
        self.assertEqual(self.gate_calls(), ['1', '0', '1', '0'])

    def test_symlink_to_outside_cannot_grant_authority(self):
        outside = self.root.parent / (self.root.name + '-outside')
        outside.write_text('outside')
        self.addCleanup(outside.unlink)
        (self.root / 'escape').symlink_to(outside)
        self.read('escape')
        self.assert_decision('deny', target='escape')
        self.assertEqual(self.gate_calls(), [])

    def test_legacy_or_corrupt_session_state_does_not_authorize(self):
        state = self.root / '.claude/policy-state/inspections-session-A.json'
        state.parent.mkdir(parents=True)
        for content in [json.dumps({'paths': [str(self.target)]}), '{', '[]',
                        json.dumps({'schema': 2, 'files': {str(self.target): '1'}})]:
            state.write_text(content)
            self.assert_decision('deny')

    def test_audit_failure_cannot_grant_or_preserve_new_inspection(self):
        helper = self.root / 'scripts/policy_audit.py'
        helper.unlink()
        self.read()
        self.assert_decision('deny')
        helper.write_text(AUDIT_STUB)
        self.assert_decision('deny')
        self.read()
        helper.unlink()
        self.assert_decision('deny')
        helper.write_text(AUDIT_STUB)
        self.assert_decision('deny')

    def test_audit_environment_path_is_used(self):
        audit_path = self.root / 'custom-receipts.jsonl'
        self.env['RATTLE_POLICY_AUDIT'] = str(audit_path)
        self.read()
        self.assert_decision('allow')
        rows = [json.loads(line) for line in audit_path.read_text().splitlines()]
        self.assertEqual(rows[0]['event'], 'inspection')
        self.assertTrue(any(r.get('gate_state') == '1' for r in rows))
        self.assertFalse((self.root / '.poc/policy-audit.jsonl').exists())

    def test_audit_and_one_shot_write_permission(self):
        self.assert_decision('deny')
        self.read()
        self.assert_decision('allow')
        self.assert_decision('deny')
        self.hook(phase='PostToolUse', response={'type': 'update', 'filePath': str(self.target)})
        rows = self.audit()
        self.assertTrue(any(r['event'] == 'inspection' and r['decision'] == 'INSPECTED' for r in rows))
        allowed = [r for r in rows if r['event'] == 'write_decision' and r['decision'] == 'ALLOW']
        self.assertEqual(len(allowed), 1)
        self.assertEqual(allowed[0]['gate_state'], '1')
        self.assertTrue(any(r['event'] == 'write_completed' for r in rows))
        self.assertTrue(any(r['event'] == 'inspection_invalidated' for r in rows))
        self.assertTrue(all(Path(r['target']).name == 'target.txt' for r in rows))
        self.assertEqual(self.gate_calls(), ['0', '1', '0'])

    def test_invalid_targets_sessions_and_gate_errors_fail_closed(self):
        for target in [None, '', '.', 'missing.txt', '../outside.txt', 42]:
            with self.subTest(target=target):
                self.assert_decision('deny', target=target)
        self.env['RATTLE_POLICY_SESSION'] = '../escape'
        self.assert_decision('deny')
        self.env['RATTLE_POLICY_SESSION'] = 'session-A'
        self.read()
        self.gate.unlink()
        result = self.assert_decision('deny')
        self.assertIn('unavailable', result['permissionDecisionReason'])
        self.assertNotIn('gate_state', self.audit()[-1])

    def test_gate_deny_distinguished_from_protocol_or_launch_error(self):
        self.read()
        for body, expected in [
            ("print('deny'); raise SystemExit(1)", 'denied'),
            ("print('garbage')", 'unavailable'),
            ("print('allow'); raise SystemExit(7)", 'unavailable'),
        ]:
            with self.subTest(body=body):
                self.gate.write_text('#!' + sys.executable + '\n' + body + '\n')
                result = self.assert_decision('deny')
                self.assertIn(expected, result['permissionDecisionReason'])
                if expected == 'denied':
                    self.assertEqual(self.audit()[-1]['gate_state'], '1')
                else:
                    self.assertNotIn('gate_state', self.audit()[-1])
        self.gate.chmod(0o644)
        self.assert_decision('deny')
        self.assertNotIn('gate_state', self.audit()[-1])

    def test_external_change_invalidates_inspection(self):
        self.read()
        original = self.target.stat()
        self.target.write_text('AFTER!\n')
        os.utime(self.target, ns=(original.st_atime_ns, original.st_mtime_ns))
        self.assert_decision('deny')
        self.read()
        replacement = self.root / 'replacement'
        replacement.write_text('before\n')
        replacement.replace(self.target)
        self.assert_decision('deny')

    def test_session_isolation_and_legacy_paths_rejected(self):
        self.read()
        self.env['RATTLE_POLICY_SESSION'] = 'session-B'
        self.assert_decision('deny')
        self.env.pop('RATTLE_POLICY_SESSION')
        state = self.root / '.claude/policy-state/inspections.json'
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({'paths': [str(self.target)]}))
        self.assert_decision('deny')
        self.read(session_id='event-session-A')
        self.assert_decision('deny', session_id='event-session-B')
        self.assert_decision('allow', session_id='event-session-A')

    def test_successful_write_invalidates_and_failed_write_never_inspects(self):
        self.read()
        self.hook(phase='PostToolUse', response={'type': 'update', 'filePath': str(self.target)})
        self.assert_decision('deny')
        self.hook(phase='PostToolUse', response={'error': 'failed'})
        self.assert_decision('deny')

    def test_only_successful_read_can_inspect_existing_project_file(self):
        for tool, target, response in [
            ('Read', 'target.txt', None),
            ('Read', 'target.txt', {}),
            ('Read', 'target.txt', {'is_error': True, 'content': 'error'}),
            ('Read', 'target.txt', {'error': 'failed'}),
            ('Read', 'target.txt', {'type': 'text'}),
            ('Read', 'target.txt', {'type': 'text', 'file': {
                'filePath': str(self.sibling), 'content': 'sibling'}}),
            ('Glob', 'target.txt', {'filenames': ['target.txt']}),
            ('Grep', 'target.txt', {'content': 'before'}),
            ('Read', '.', {'content': 'listing'}),
            ('Read', 'absent.txt', {'content': 'missing'}),
        ]:
            with self.subTest(tool=tool, target=target, response=response):
                self.hook(tool, target, 'PostToolUse', response)
                self.assert_decision('deny')
        self.read()
        self.assert_decision('allow')

    def test_exact_normalized_file_not_sibling(self):
        self.assert_decision('deny')
        self.read()
        self.assert_decision('deny', target='sibling.txt')
        self.assert_decision('allow', target='./child/../target.txt')
        self.assertEqual(self.gate_calls(), ['0', '0', '1'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
