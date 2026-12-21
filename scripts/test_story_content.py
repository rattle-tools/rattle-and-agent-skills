"""Keep the story's enforcement/proof distinction and its scope explicit."""
from pathlib import Path
import unittest


class StoryContentTests(unittest.TestCase):
    def test_refund_example_distinguishes_contract_proof_from_runtime_integration(self):
        html = Path('site/index.html').read_text()
        chapter = html.split('data-step="2"', 1)[1].split('</section>', 1)[0]
        for phrase in ('Hooks enforce a rule you write.', 'write only after inspection',
                       'coordinate steps, branches, and retries', 'Example 1 of 2: refunds',
                       'Example 2 of 2: deployment', 'every case Rattle checks', "needs testing"):
            self.assertIn(phrase, chapter)
        self.assertIn('refund-example', chapter)
        self.assertNotIn('Illustration only', chapter)
        self.assertNotIn('proof holds down to the compiled binary', chapter)


if __name__ == '__main__':
    unittest.main()
