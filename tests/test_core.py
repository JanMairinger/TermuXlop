# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termuxlop.config import DEFAULT, load, save, validate
from termuxlop.banner import render, LOGO_WIDTH, logo_rows

class CoreTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "config" / "settings.json"
            data = dict(DEFAULT, name="Test", language="cs")
            save(data, path)
            self.assertEqual(load(path), data)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_reject_control_char(self):
        with self.assertRaises(ValueError):
            validate(dict(DEFAULT, name="bad\033[2J"))

    def test_reject_unknown_theme(self):
        with self.assertRaises(ValueError):
            validate(dict(DEFAULT, theme="unknown"))

    def test_banner(self):
        with patch.dict("os.environ", {"NO_COLOR": "1"}):
            self.assertIn("TERMUXLOP", render(width=30))
            self.assertIn("01010100 01011000", render(width=40))
            self.assertEqual(len(logo_rows(40)), 13)
            self.assertEqual(len(logo_rows(80)), 13)
            self.assertEqual(len(logo_rows(120)), 7)
            self.assertEqual(len(logo_rows(68)), 13)
            self.assertIn("0101010101  0101010101", render(width=68))
            self.assertEqual(len(logo_rows(40, max_rows=10)), 1)
            self.assertEqual(logo_rows(80, max_rows=0), ())
            lines = render(width=LOGO_WIDTH+4).splitlines()
            self.assertTrue(all(len(line) <= LOGO_WIDTH+4 for line in lines))
            self.assertIn("XLOP.cz", render(width=80))
            for width in range(1, 151):
                for theme in ("ice-blue", "matrix", "minimal"):
                    self.assertTrue(all(len(line) <= width
                                        for line in render(theme, width).splitlines()))
                for height in (0, 1, 6, 7, 12, 13, 24):
                    rows = logo_rows(width, max_rows=height)
                    self.assertLessEqual(len(rows), height)
                    self.assertTrue(all(sum(len(text) for text, _ in row) <= width
                                        for row in rows))

if __name__ == "__main__":
    unittest.main()
