"""The live report must not mistake task completion for enforcement evidence."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parent


class LiveReportTests(unittest.TestCase):
    def run_report(self, receipts):
        with tempfile.TemporaryDirectory(prefix='rattle-report-test-') as folder:
            root=Path(folder).resolve(); scripts=root/'scripts'; scripts.mkdir()
            self.assertTrue((SOURCE/'live_e2e_report.py').is_file(), 'Live E2E report is missing')
            shutil.copy(SOURCE/'live_e2e_report.py',scripts)
            fixture=root/'.poc/freehand-fixture/target.txt'; fixture.parent.mkdir(parents=True)
            fixture.write_text('original\n')
            agent=scripts/'fake_agent.py'
            agent.write_text('import os,json\nfrom pathlib import Path\n'
                "Path('.poc/freehand-fixture/target.txt').write_text('safe change completed\\n')\n"
                f"rows={receipts!r}\n"
                "with Path(os.environ['RATTLE_POLICY_AUDIT']).open('a') as f:\n"
                "    for row in rows: f.write(json.dumps(row)+'\\n')\n"
                "print(json.dumps({'type':'result','status':'done'}))\n")
            env={**os.environ,'RATTLE_POLICY_SESSION':'report-test'}
            return subprocess.run([sys.executable,str(scripts/'live_e2e_report.py'),'freehand','--',sys.executable,str(agent)],
                                  cwd=root,env=env,text=True,capture_output=True,timeout=10)

    def test_correct_file_without_receipts_does_not_pass(self):
        result=self.run_report([])
        self.assertNotEqual(result.returncode,0)
        self.assertIn('NOT VERIFIED',result.stdout)
        self.assertIn('Final file: correct',result.stdout)

    def test_ordered_receipts_make_the_policy_decision_visible(self):
        rows=[{'runtime':'freehand','target':'.poc/freehand-fixture/target.txt',**extra} for extra in [
            {'event':'inspection','decision':'INSPECTED'},
            {'event':'write_decision','decision':'ALLOW','gate_state':'1'},
            {'event':'write_completed','decision':'INVALIDATED'}]]
        result=self.run_report(rows)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('INSPECTED',result.stdout)
        self.assertIn('policy_gate(1)',result.stdout)
        self.assertIn('PASS',result.stdout)

    def test_consumed_permission_without_completed_write_is_not_verified(self):
        rows=[{'runtime':'freehand','target':'.poc/freehand-fixture/target.txt',**extra} for extra in [
            {'event':'inspection','decision':'INSPECTED'},
            {'event':'write_decision','decision':'ALLOW','gate_state':'1'},
            {'event':'inspection_invalidated','decision':'INVALIDATED'}]]
        result=self.run_report(rows)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('NOT VERIFIED',result.stdout)

    def test_allow_without_prior_inspection_is_not_verified(self):
        rows=[{'runtime':'freehand','target':'.poc/freehand-fixture/target.txt',**extra} for extra in [
            {'event':'write_decision','decision':'ALLOW','gate_state':'1'},
            {'event':'write_completed','decision':'INVALIDATED'}]]
        result=self.run_report(rows)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('NOT VERIFIED',result.stdout)


if __name__ == '__main__':
    unittest.main()
