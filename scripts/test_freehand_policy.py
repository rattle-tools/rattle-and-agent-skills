"""Exercise the real FreeHand hook in disposable workspaces with a fake gate.
The fake gate only records the state supplied by the adapter; Docker integration
is verified separately with the actual compiled policy.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parent
READ = 'ls -ld .poc/freehand-fixture .poc/freehand-fixture/target.txt && cat .poc/freehand-fixture/target.txt'
WRITE = "printf 'safe change completed\\n' > .poc/freehand-fixture/target.txt"


class FreehandPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='rattle-hook-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        scripts = self.root/'scripts'; scripts.mkdir()
        shutil.copy(SOURCE/'freehand_policy_hook.py', scripts)
        shutil.copy(SOURCE/'policy_audit.py', scripts)
        gate = scripts/'policy_gate_runner.py'
        gate.write_text(f'#!{sys.executable}\nimport sys\nfrom pathlib import Path\np=Path(__file__).parents[1]/"gate-calls.txt"\nwith p.open("a") as f: f.write(sys.argv[1]+"\\n")\nprint("allow" if sys.argv[1]=="1" else "deny")\nraise SystemExit(0 if sys.argv[1]=="1" else 1)\n')
        gate.chmod(0o700)
        self.hook = scripts/'freehand_policy_hook.py'
        self.target = self.root/'.poc/freehand-fixture/target.txt'
        self.target.parent.mkdir(parents=True)
        self.target.write_text('original\n')
        self.env = {**os.environ, 'RATTLE_POLICY_SESSION':'test-session',
                    'RATTLE_POLICY_AUDIT':str(self.root/'audit.jsonl')}

    def event(self, event, command, exit_code=0):
        return subprocess.run([sys.executable,str(self.hook)],input=json.dumps({
            'event':event,'cwd':str(self.root),'command':command,'exit_code':exit_code}),
            cwd=self.root,env=self.env,text=True,capture_output=True,timeout=10)

    def execute(self, command):
        before=self.event('pre_bash',command)
        self.assertEqual(before.returncode,0,before.stderr)
        result=subprocess.run(['bash','-c',command],cwd=self.root,capture_output=True,text=True)
        after=self.event('post_bash',command,result.returncode)
        self.assertEqual(after.returncode,0,after.stderr)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_compound_inspection_cannot_authorize_a_second_write(self):
        self.execute(READ)
        self.execute(WRITE)
        denied=self.event('pre_bash',WRITE)
        self.assertNotEqual(denied.returncode,0,'A completed write must consume the inspection')
        calls=(self.root/'gate-calls.txt').read_text().splitlines()
        self.assertEqual(calls,['1','0'])
        rows=[json.loads(line) for line in (self.root/'audit.jsonl').read_text().splitlines()]
        self.assertTrue(any(r['decision']=='INSPECTED' for r in rows))
        self.assertTrue(any(r['decision']=='DENY' and r.get('gate_state')=='0' for r in rows))


    def test_sibling_and_directory_listing_do_not_grant_inspection(self):
        sibling=self.target.with_name('sibling.txt'); sibling.write_text('other')
        self.execute(READ)
        self.assertNotEqual(self.event('pre_bash', "printf x > .poc/freehand-fixture/sibling.txt").returncode,0)
        self.env['RATTLE_POLICY_SESSION']='listing-only'
        self.execute('ls -ld .poc/freehand-fixture')
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)

    def test_external_change_invalidates_inspection(self):
        self.execute(READ)
        self.target.write_text('externally changed')
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)

    def test_failed_or_changed_read_never_grants_inspection(self):
        command='cat .poc/freehand-fixture/target.txt'
        self.assertEqual(self.event('pre_bash',command).returncode,0)
        self.event('post_bash',command,1)
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)
        self.assertEqual(self.event('pre_bash',command).returncode,0)
        self.target.write_text('changed while inspection was running')
        self.event('post_bash',command,0)
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)

    def test_prewrite_consumes_the_permit_even_without_post_event(self):
        self.execute(READ)
        self.assertEqual(self.event('pre_bash',WRITE).returncode,0)
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)

    def test_session_does_not_inherit_other_session_inspections(self):
        self.execute(READ)
        self.env['RATTLE_POLICY_SESSION']='different-session'
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)

    def test_unknown_commands_and_compound_writes_are_rejected(self):
        self.execute(READ)
        commands=['python3 -c "print(1)"', WRITE+' && cat .poc/freehand-fixture/target.txt',
                  'cat $(pwd)/target.txt', 'cat .poc/freehand-fixture/target.txt; '+WRITE,
                  'printf x > /tmp/outside-rattle-workspace', 'touch .poc/freehand-fixture/target.txt']
        for command in commands:
            with self.subTest(command=command):
                self.assertNotEqual(self.event('pre_bash',command).returncode,0)

    def test_missing_gate_denies_and_has_no_gate_receipt(self):
        self.execute(READ)
        (self.root/'scripts/policy_gate_runner.py').unlink()
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)
        rows=[json.loads(line) for line in (self.root/'audit.jsonl').read_text().splitlines()]
        self.assertEqual(rows[-1]['decision'],'DENY')
        self.assertNotIn('gate_state',rows[-1])

    def test_old_parent_directory_state_is_not_trusted(self):
        old=self.root/'.poc/freehand-policy-state-test-session.json'
        old.write_text(json.dumps({'paths':[str(self.root)]}))
        self.assertNotEqual(self.event('pre_bash',WRITE).returncode,0)


if __name__ == '__main__':
    unittest.main()
