# SPDX-License-Identifier: GPL-3.0-only
import ast
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from termuxlop import control, i18n, menus


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)

    def put(self, lang, messages):
        (self.directory / (lang + ".json")).write_text(
            json.dumps(messages, ensure_ascii=False), encoding="utf-8")

    def test_shipped_catalogs_and_static_lookup_ids(self):
        en = i18n.validate("en", complete=True)
        cs = i18n.validate("cs", complete=True)
        self.assertEqual(en.keys(), cs.keys())
        self.assertGreater(len(en), 400)
        for path in i18n._LOCALES.parent.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "t":
                    expression = node.args[1]
                    candidates = (expression.body, expression.orelse) if isinstance(expression, ast.IfExp) else (expression,)
                    for msg in candidates:
                        if isinstance(msg, ast.Constant) and isinstance(msg.value, str):
                            self.assertIn(msg.value, en, (path, node.lineno))
        self.assertEqual(i18n.t("cs", "app.welcome_name", name="Jan"), "\nVítej, Jan")
        self.assertEqual(i18n.t("cs", "common.press_enter_return"), "Stiskni Enter pro návrat")

    def test_third_catalog_without_changing_ui_or_supported_languages(self):
        self.put("en", dict(i18n.validate("en")))
        self.put("de", {"common.press_enter_return": "Eingabetaste drücken"})
        with patch.object(i18n, "_LOCALES", self.directory), patch("builtins.input") as prompt:
            menus.pause("de")
            prompt.assert_called_once_with("Eingabetaste drücken")
            self.assertEqual(i18n.t("de", "app.welcome_name", name="Jan"), "\nWelcome, Jan")
            self.assertEqual(control.tabs("de")[-1][0], "Setup")
            self.assertEqual(i18n.t("../cs", "app.welcome_name", name="Jan"), "\nWelcome, Jan")
            self.assertEqual(i18n.t("zz", "app.welcome_name", name="Jan"), "\nWelcome, Jan")
            with self.assertRaisesRegex(i18n.CatalogError, "Unknown English message ID"):
                i18n.t("de", "app.missing")
        with self.assertRaises(i18n.CatalogError):
            i18n.validate("de", directory=self.directory, complete=True)

    def test_malformed_optional_catalog_falls_back_and_keeps_confirmation_token(self):
        self.put("en", {"app.prompt": "Confirm [{yes_key}/N]: ", "app.name": "Name"})
        (self.directory / "cs.json").write_bytes(b"\xff invalid UTF-8")
        with patch.object(i18n, "_LOCALES", self.directory):
            self.assertEqual(i18n.t("cs", "app.prompt"), "Confirm [a/N]: ")
        with self.assertRaisesRegex(i18n.CatalogError, "Invalid locale catalog cs"):
            i18n.validate("cs", directory=self.directory)

    def test_reject_duplicate_invalid_structure_and_unsafe_fields(self):
        self.put("en", {"app.confirm": "Type {token}"})
        broken = (
            '{"app.confirm":"{token}","app.confirm":"{token}"}',
            '[]',
            '{"app.confirm": false}',
            '{"app.confirm": "{token.name}"}',
            '{"app.confirm": "{unexpected}"}',
            '{"app.confirm": "\\u001b[0m {token}"}',
            '{"app.confirm": "{"}',
        )
        for locale, content in zip(("de", "fr", "it", "es", "nl", "pt", "sk"), broken):
            with self.subTest(locale=locale):
                (self.directory / (locale + ".json")).write_text(content, encoding="utf-8")
                with self.assertRaises(i18n.CatalogError):
                    i18n.validate(locale, directory=self.directory)
                with patch.object(i18n, "_LOCALES", self.directory):
                    self.assertEqual(i18n.t(locale, "app.confirm", token="YES"), "Type YES")

    def test_malformed_or_missing_canonical_always_fails(self):
        with patch.object(i18n, "_LOCALES", self.directory):
            with self.assertRaisesRegex(i18n.CatalogError, "Invalid locale catalog en"):
                i18n.t("en", "app.name")
