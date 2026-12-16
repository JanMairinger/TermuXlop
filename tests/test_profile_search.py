# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from termuxlop.menus import index_for


class ProfileSearch(unittest.TestCase):
    entries = [{"name": "Local", "command": "private"},
               {"name": "Český", "host": "example.org", "user": "admin"}]

    def select(self, *answers):
        with patch("builtins.input", side_effect=answers), patch("builtins.print") as output:
            result = index_for(self.entries, "cs")
        return result, output

    def test_original_number(self):
        for query in ("/ČES", "/EXAMPLE", "/Admin"):
            result, output = self.select(query, "2")
            self.assertEqual(result, 1)
            output.assert_called_with("02  Český")

    def test_hidden_number_rejected(self):
        with self.assertRaises(ValueError):
            self.select("/admin", "1")

    def test_reset_and_cancel(self):
        self.assertEqual(self.select("/admin", "/", "1")[0], 0)
        result, output = self.select("/private", "")
        self.assertIsNone(result)
        output.assert_called_with("Žádné výsledky")
