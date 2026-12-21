"""Audit receipts contain decisions, not prompts, tool output, or credentials."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class AuditTests(unittest.TestCase):
    def test_receipt_records_gate_state_and_relative_target_without_command_data(self):
        path = Path(__file__).with_name('policy_audit.py')
        self.assertTrue(path.is_file(), 'Shared audit recorder is missing')
        spec = importlib.util.spec_from_file_location('policy_audit', path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.dict(os.environ, {'RATTLE_POLICY_AUDIT': str(root/'receipt.jsonl')}, clear=False):
                mod.record(root, 'freehand', 'write_decision', root/'target.txt', 'DENY', 'Inspection required', gate_state='0')
            row = json.loads((root/'receipt.jsonl').read_text())
            self.assertEqual(row['target'], 'target.txt')
            self.assertEqual(row['decision'], 'DENY')
            self.assertEqual(row['gate_state'], '0')
            self.assertNotIn('command', row)
            self.assertNotIn('tool_output', row)


if __name__ == '__main__':
    unittest.main()
