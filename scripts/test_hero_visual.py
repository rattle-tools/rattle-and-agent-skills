"""Regression checks for the supplied ordered-execution hero."""
from pathlib import Path
from html.parser import HTMLParser
import unittest


class HeroParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.dots = []
        self.svg = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get('class') or '').split()
        if tag == 'svg' and 'assurance-diagram' in classes:
            self.svg = attrs.get('role') == 'img'
        if tag == 'circle' and 'execution-dot' in classes:
            self.dots.append(attrs)


class HeroTests(unittest.TestCase):
    def test_reference_layout_has_animated_order_and_a_blocked_shortcut(self):
        html = Path('site/index.html').read_text()
        hero = html.split('<figure class="hero-visual">')[1].split('</figure>')[0]
        css = Path('site/styles.css').read_text()
        parser = HeroParser()
        parser.feed(hero)
        self.assertTrue(parser.svg)
        for label in ('ENFORCED ORDER', '1  verify', '2  act', '3  log', 'complete', 'step 2 skipped'):
            self.assertIn(label, hero)
        self.assertEqual(len(parser.dots), 2)
        self.assertIn('blocked-flow', hero)
        self.assertIn('@keyframes ordered-execution', css)
        self.assertIn('@keyframes blocked-action', css)
        self.assertIn('prefers-reduced-motion: reduce', css)
        self.assertIn('.execution-dot, .blocked-flow, .order-station', css)
        self.assertIn('Pause animation', hero)


if __name__ == '__main__':
    unittest.main()
