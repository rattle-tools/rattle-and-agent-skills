"""Exercise the real Claude Code setup script against fake CLI fixtures.

No network, Docker workload, real login, or model request is used here.
Run: python3 -m unittest discover -s scripts -p 'test_claude_setup.py' -v

Regression coverage: the committed .claude/settings.json already registers
the policy hook for CI. The installer used to also write
.claude/settings.local.json with the same hook, so Claude Code ran it twice
per action. The second invocation always saw "not inspected" (the first
invocation's ALLOW already consumed it), so every live write was silently
denied right after being allowed. See docs/e2e-walkthrough.md.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]


class ClaudeSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='rattle claude setup tests ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / 'project'
        self.root.mkdir()
        shutil.copytree(SOURCE / 'scripts', self.root / 'scripts')
        (self.root / '.claude').mkdir()
        # Mirror the real committed file: it already registers the hook.
        (self.root / '.claude/settings.json').write_text(json.dumps({
            'hooks': {
                'PreToolUse': [{'matcher': 'Write|Edit|NotebookEdit',
                                 'hooks': [{'type': 'command', 'command': 'python3 .claude/hooks/policy_hook.py'}]}],
                'PostToolUse': [{'matcher': 'Read|Glob|Grep|Write|Edit|NotebookEdit',
                                  'hooks': [{'type': 'command', 'command': 'python3 .claude/hooks/policy_hook.py'}]}],
            }
        }))
        self.bin = Path(self.temp.name) / 'bin'
        self.bin.mkdir()
        self.env = os.environ.copy()
        self.env.update(PATH=str(self.bin) + os.pathsep + os.environ['PATH'])
        self.tool('docker', 'raise SystemExit(0)\n')
        self.tool('claude', 'raise SystemExit(0)\n')
        self.tool('npm', 'raise SystemExit(0)\n')
        self.tool('python3', '''
if sys.argv[1:] == ['scripts/download_policy_artifact.py']:
    gate = Path('.poc/policy_gate'); gate.parent.mkdir(parents=True, exist_ok=True)
    gate.write_text('test fixture only'); gate.chmod(0o700)
elif sys.argv[1:] == ['scripts/run_local_e2e.py']:
    print('DETERMINISTIC TEST FIXTURE')
else:
    os.execv(sys.executable, [sys.executable] + sys.argv[1:])
''')

    def tool(self, name, body):
        path = self.bin / name
        path.write_text(f'#!{sys.executable}\nimport sys, os, json\nfrom pathlib import Path\n' + body)
        path.chmod(0o700)

    def setup(self):
        return subprocess.run(['bash', 'scripts/setup_local_e2e.sh'], cwd=self.root,
                              input='1\ny\n', text=True, capture_output=True, timeout=15, env=self.env)

    def test_installer_does_not_duplicate_a_hook_already_in_settings_json(self):
        result = self.setup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('already registers the policy hook', result.stdout)
        self.assertFalse((self.root / '.claude/settings.local.json').exists(),
                          'installer must not write a duplicate hook that would run twice per action')

    def test_installer_writes_local_settings_when_committed_file_lacks_the_hook(self):
        (self.root / '.claude/settings.json').write_text('{}')
        result = self.setup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        local = self.root / '.claude/settings.local.json'
        self.assertTrue(local.exists())
        self.assertIn('policy_hook.py', local.read_text())


if __name__ == '__main__':
    unittest.main()
