# SPDX-License-Identifier: GPL-3.0-only
import os
import tempfile
import unittest
from unittest.mock import patch
from termuxlop import __main__ as app, config, catalog, control, i18n


class LanguageTests(unittest.TestCase):
    def test_profile_switch_persists(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, XDG_CONFIG_HOME=root):
            data = dict(config.DEFAULT, name="Test")
            for number,lang,tab in (("2","cs","Nastavení"),("1","en","Setup")):
                with patch("builtins.input",side_effect=[number,""]):
                    app.profile(data)
                data = config.load()
                self.assertEqual((data["language"],data["name"]),(lang,"Test"))
                self.assertEqual(control.tabs(lang)[-1][0],tab)
            self.assertEqual(i18n.validate("cs", complete=True).keys(), i18n.validate("en").keys())

    def test_catalog_confirmation_language(self):
        profile = dict(name="Lab",host="example.org",user="test",port=22)
        for lang,title,token,wrong in (("cs","Katalog Dockeru","ANO","YES"),
                                       ("en","Docker catalog","YES","ANO")):
            with patch.object(catalog.bios,"choose",return_value=(True,"1")) as choose, \
                 patch("builtins.input",side_effect=["","","",wrong]) as prompt, \
                 patch("builtins.print"),patch.object(catalog.docker_list,"safe_run") as deploy:
                self.assertFalse(catalog.menu(profile,lang,"hi-tech",False,None))
                self.assertEqual(choose.call_args.args[0],title)
                self.assertEqual(choose.call_args.kwargs["lang"],lang)
                self.assertIn(token,prompt.call_args.args[0])
                deploy.assert_not_called()
