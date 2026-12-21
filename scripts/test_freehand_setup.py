"""Exercise the real shell setup/launcher with explicit fake CLI fixtures.

No network, Docker workload, real login, or model request is used here.
Run: python3 -m unittest discover -s scripts -p 'test_freehand_setup.py' -v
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


class FreehandSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='rattle login tests ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / 'project with spaces'
        self.root.mkdir()
        shutil.copytree(SOURCE / 'scripts', self.root / 'scripts')
        self.bin = Path(self.temp.name) / 'bin'
        self.bin.mkdir()
        self.log = Path(self.temp.name) / 'calls.jsonl'
        self.home = self.root / '.poc/freehand-home'
        self.env = os.environ.copy()
        for name in list(self.env):
            if name.endswith('_API_KEY') or name in ('FREEHAND_HOME', 'OPENAI_ACCESS_TOKEN'):
                self.env.pop(name)
        self.env.update(PATH=str(self.bin) + os.pathsep + os.environ['PATH'], TEST_LOG=str(self.log))
        self.tool('docker', 'raise SystemExit(0)\n')
        self.tool('python3', '''
if sys.argv[1:] == ['scripts/download_policy_artifact.py']:
    gate = Path('.poc/policy_gate'); gate.parent.mkdir(parents=True, exist_ok=True)
    gate.write_text('test fixture only'); gate.chmod(0o700)
elif sys.argv[1:] == ['scripts/run_local_e2e.py']:
    print('DETERMINISTIC TEST FIXTURE')
else:
    os.execv(sys.executable, [sys.executable] + sys.argv[1:])
''')
        self.tool('freehand', '''
args = sys.argv[1:]
home = Path(os.environ.get('FREEHAND_HOME', 'unused-default'))
with open(os.environ['TEST_LOG'], 'a') as log:
    log.write(json.dumps({'args': args, 'home': str(home)}) + '\\n')
if args == ['status']:
    raise SystemExit(0 if (home / 'test-login-marker').is_file() else 1)
if args == ['login']:
    if os.environ.get('TEST_LOGIN_FAIL'):
        raise SystemExit(1)
    home.mkdir(parents=True, exist_ok=True)
    (home / 'test-login-marker').write_text('fixture, not a credential')
    cfg = home / 'config.json'
    data = json.loads(cfg.read_text()); data['provider'] = 'anthropic'
    cfg.write_text(json.dumps(data))
    raise SystemExit(0)
if '-p' in args:
    print('MODEL RUN FIXTURE'); raise SystemExit(0)
raise SystemExit(2)
''')

    def tool(self, name, body):
        path = self.bin / name
        path.write_text(f'#!{sys.executable}\nimport sys, os, json\nfrom pathlib import Path\n' + body)
        path.chmod(0o700)

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def setup(self, answer: 'str | None' = 'y', **env):
        return subprocess.run(['bash', 'scripts/setup_local_e2e.sh'], cwd=self.root,
                              input='2\ny\n' + (answer + '\n' if answer is not None else ''),
                              text=True, capture_output=True, timeout=15, env={**self.env, **env})

    def prepare_launcher(self):
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / 'config.json').write_text('{}')
        gate = self.root / '.poc/policy_gate'; gate.write_text('fixture'); gate.chmod(0o700)

    def launch(self):
        return subprocess.run(['bash', 'scripts/run_freehand_local_e2e.sh'], cwd=self.root,
                              text=True, capture_output=True, timeout=15, env=self.env)

    def test_setup_offers_login_in_the_same_profile_as_the_launcher(self):
        result = self.setup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Sign into FreeHand for this experiment now?', result.stdout)
        logins = [c for c in self.calls() if c['args'] == ['login']]
        self.assertEqual(len(logins), 1)
        self.assertEqual(logins[0]['home'], str(self.home))
        self.assertFalse(any('-p' in c['args'] for c in self.calls()))
        launched = self.launch()
        # The fake CLI verifies profile propagation, not enforcement. It emits
        # no policy receipts, so the real report must refuse to claim PASS.
        self.assertNotEqual(launched.returncode, 0)
        self.assertIn('NOT VERIFIED', launched.stdout)
        self.assertTrue(any('-p' in c['args'] and c['home'] == str(self.home) for c in self.calls()))

    def test_skipped_login_prints_runnable_scoped_command(self):
        result = self.setup('n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(c['args'] == ['login'] for c in self.calls()))
        command = next(line.strip() for line in result.stdout.splitlines()
                       if line.strip().startswith('FREEHAND_HOME=') and line.strip().endswith('freehand login'))
        result = subprocess.run(['bash', '-c', command], cwd='/', env=self.env,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls()[-1]['home'], str(self.home))

    def test_eof_does_not_start_login(self):
        result = self.setup(None)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Login pending', result.stdout)
        self.assertFalse(any(c['args'] == ['login'] for c in self.calls()))

    def test_failed_login_keeps_setup_and_shows_recovery(self):
        result = self.setup('y', TEST_LOGIN_FAIL='1')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Login pending', result.stdout)
        self.assertIn('FREEHAND_HOME=', result.stdout)
        self.assertFalse(any('-p' in c['args'] for c in self.calls()))

    def test_setup_reuses_profile_and_preserves_provider(self):
        self.prepare_launcher()
        (self.home / 'test-login-marker').write_text('fixture')
        (self.home / 'config.json').write_text(json.dumps({'provider': 'anthropic', 'model': 'example-model'}))
        result = self.setup(None)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(c['args'] == ['login'] for c in self.calls()))
        cfg = json.loads((self.home / 'config.json').read_text())
        self.assertEqual(cfg['provider'], 'anthropic')
        self.assertEqual(cfg['model'], 'example-model')
        self.assertIn('pre_bash', cfg['hooks'])

    def test_missing_login_blocks_before_fixture_reset_or_model_request(self):
        self.prepare_launcher()
        fixture = self.root / '.poc/freehand-fixture'; fixture.mkdir()
        sentinel = fixture / 'preserve.txt'; sentinel.write_text('keep')
        result = self.launch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('FREEHAND_HOME=', result.stderr)
        self.assertIn('freehand login', result.stderr)
        self.assertEqual(sentinel.read_text(), 'keep')
        self.assertFalse(any('-p' in c['args'] for c in self.calls()))

    def test_other_freehand_home_is_not_used_for_the_experiment(self):
        self.prepare_launcher()
        other = Path(self.temp.name) / 'other-profile'; other.mkdir()
        (other / 'test-login-marker').write_text('fixture')
        self.env['FREEHAND_HOME'] = str(other)
        result = self.launch()
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any(c['args'] == ['status'] and c['home'] == str(self.home) for c in self.calls()))
        self.assertFalse(any('-p' in c['args'] for c in self.calls()))


if __name__ == '__main__':
    unittest.main()
