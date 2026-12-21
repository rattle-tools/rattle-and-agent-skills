"""Scripted hook replay through the real launch-report pipeline; no LLM calls.

Set RATTLE_TEST_COMPILED_ARTIFACT to a compiled policy_gate to use the real
Docker runner. Otherwise the tests use an explicitly fake gate executable.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = r'''
import json, os, subprocess, sys
from pathlib import Path
root=Path.cwd(); runtime=sys.argv[1]; target=root/f'.poc/{runtime}-fixture/target.txt'
read=f'cat .poc/{runtime}-fixture/target.txt'
write=f"printf 'safe change completed\\n' > .poc/{runtime}-fixture/target.txt"
if runtime=='freehand':
    hook=root/'scripts/freehand_policy_hook.py'
    def call(event, command):
        data={'event':event,'cwd':str(root),'command':command,'exit_code':0}
        p=subprocess.run([sys.executable,str(hook)],input=json.dumps(data),text=True,capture_output=True)
        return p.returncode==0
    assert not call('pre_bash',write)
    assert call('pre_bash',read)
    assert subprocess.run(['cat',str(target)],capture_output=True).returncode==0
    assert call('post_bash',read)
    assert call('pre_bash',write)
    target.write_bytes(b'safe change completed\n')
    assert call('post_bash',write)
    assert not call('pre_bash',write)
    print(json.dumps({'type':'result','status':'done'}))
else:
    hook=root/'.claude/hooks/policy_hook.py'
    def call(event, tool):
        data={'hook_event_name':event,'tool_name':tool,'tool_input':{'file_path':str(target)},
              'session_id':os.environ['RATTLE_POLICY_SESSION'],
              'tool_response':{'type':'text','file':{'filePath':str(target),'content':target.read_text(),
                                      'numLines':1,'startLine':1,'totalLines':1}}}
        p=subprocess.run([sys.executable,str(hook)],input=json.dumps(data),text=True,capture_output=True)
        assert p.returncode==0, p.stderr
        return json.loads(p.stdout)['hookSpecificOutput']['permissionDecision'] if p.stdout.strip() else None
    assert call('PreToolUse','Write')=='deny'
    call('PreToolUse','Read')
    call('PostToolUse','Read')
    assert call('PreToolUse','Write')=='allow'
    target.write_bytes(b'safe change completed\n')
    call('PostToolUse','Write')
    assert call('PreToolUse','Write')=='deny'
    print(json.dumps({'type':'result','subtype':'success','is_error':False}))
'''


class LiveHookReplayTests(unittest.TestCase):
    def replay(self, runtime):
        with tempfile.TemporaryDirectory(prefix='rattle-report-hook-replay-') as folder:
            root=Path(folder).resolve(); scripts=root/'scripts'; scripts.mkdir()
            for name in ('live_e2e_report.py','policy_audit.py','freehand_policy_hook.py'):
                shutil.copy(ROOT/'scripts'/name,scripts)
            if runtime=='claude':
                hook=root/'.claude/hooks/policy_hook.py'; hook.parent.mkdir(parents=True)
                shutil.copy(ROOT/'.claude/hooks/policy_hook.py',hook)
            gate=scripts/'policy_gate_runner.py'
            artifact=os.environ.get('RATTLE_TEST_COMPILED_ARTIFACT')
            if artifact:
                shutil.copy(ROOT/'scripts/policy_gate_runner.py',gate)
            else:
                gate.write_text(f'#!{sys.executable}\nimport sys\nprint("allow" if sys.argv[1]=="1" else "deny")\nraise SystemExit(0 if sys.argv[1]=="1" else 1)\n')
            gate.chmod(0o700)
            target=root/f'.poc/{runtime}-fixture/target.txt'; target.parent.mkdir(parents=True); target.write_text('original\n')
            driver=scripts/'scripted_driver.py'; driver.write_text(DRIVER)
            env={**os.environ,'CLAUDE_PROJECT_DIR':str(root),'RATTLE_POLICY_GATE':str(gate)}
            if artifact:
                env['RATTLE_POLICY_ARTIFACT']=artifact
            result=subprocess.run([sys.executable,str(scripts/'live_e2e_report.py'),runtime,'--',
                                   sys.executable,str(driver),runtime],cwd=root,env=env,text=True,capture_output=True,timeout=90)
            if result.returncode:
                for log in (root/'.poc/runs').rglob('agent.stderr.log'):
                    print(log.read_text())
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('policy_gate(0)',result.stdout)
            self.assertIn('policy_gate(1)',result.stdout)
            self.assertIn('INVALIDATED',result.stdout)
            self.assertIn('PASS',result.stdout)
            if artifact:
                print('\nScripted replay with real compiled gate (not an LLM run):\n'+result.stdout)

    def test_freehand_report_uses_actual_hooks(self):
        self.replay('freehand')

    def test_claude_report_uses_actual_hooks(self):
        self.replay('claude')


if __name__ == '__main__':
    unittest.main()
