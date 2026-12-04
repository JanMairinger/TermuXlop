# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termuxlop.config import DEFAULT, load, save, validate
from termuxlop.banner import render, LOGO_WIDTH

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
            self.assertIn("TERMUXLOP", render(width=40))
            lines = render(width=LOGO_WIDTH+4).splitlines()
            self.assertTrue(all(len(line) <= LOGO_WIDTH+4 for line in lines))
            self.assertIn("XLOP.cz", render(width=80))

if __name__ == "__main__":
    unittest.main()
