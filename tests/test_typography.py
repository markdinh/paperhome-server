import unittest
from unittest.mock import patch

import typography


from pathlib import Path
FONTS = Path(__file__).resolve().parents[1] / 'assets/fonts'


class TypographyTests(unittest.TestCase):
    def test_font_licenses_exist(self):
        for key in typography.FONTS:
            self.assertTrue((FONTS / f'{key}.OFL.txt').is_file())

    @unittest.skipUnless(all((FONTS / f'{k}.ttf').is_file() for k in typography.FONTS),
                         'Font binaries are not redistributed; install them locally to run this test')
    def test_default_fonts_exist(self):
        for key in typography.FONTS:
            self.assertTrue((FONTS / f'{key}.ttf').is_file())
        with patch.object(typography, 'load_settings', return_value={}):
            self.assertEqual(typography.preferences(), typography.DEFAULT)
            self.assertEqual(len(typography.render_style()['fonts']), 3)

    def test_ranges_and_font_allowlist(self):
        for key, (low, high) in typography.RANGES.items():
            for value in (low, high):
                typography.validate({**typography.DEFAULT, key: value})
            for value in (low-1, high+1, False, '24'):
                with self.assertRaises(ValueError):
                    typography.validate({**typography.DEFAULT, key: value})
        for invalid in [dict(body='../unknown'), dict(calendar_weight=450), dict(extra=1)]:
            with self.assertRaises(ValueError):
                typography.validate({**typography.DEFAULT, **invalid})
