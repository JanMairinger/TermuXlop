# SPDX-License-Identifier: GPL-3.0-only
import os
import tempfile
import unittest
from unittest.mock import patch, Mock
from termuxlop import onboarding as guide, config, tools, __main__ as app


@patch("builtins.print")
class OnboardingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, HOME=tmp.name, XDG_CONFIG_HOME=tmp.name+"/cfg")
        env.start()
        self.addCleanup(env.stop)
        self.agent = Mock()
        self.agent.vault.matches.return_value = False

    def test_once(self,_):
        with patch.object(app.sys.stdin,"isatty",return_value=True),patch.object(app.sys,"argv",["termuxlop"]), \
             patch.object(app,"interactive",return_value=0),patch.object(guide,"run",side_effect=lambda d,*_:d) as run, \
             patch("builtins.input",side_effect=["2","Alex"]):
            self.assertEqual(app.main(),0)
            self.assertEqual(app.main(),0)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0]["language"],"cs")

    def test_demo_and_skip(self,_):
        with patch("builtins.input",side_effect=["5","r","","0"]),patch.object(guide.subprocess,"run") as remote, \
             patch.object(tools,"write_profiles") as save:
            self.assertEqual(guide.run(config.DEFAULT,self.agent,Mock()),config.DEFAULT)
            remote.assert_not_called()
            save.assert_not_called()

    def test_checks(self,output):
        with patch("builtins.input",side_effect=["Demo","example.org","demo","2222","","a"]):
            guide.add_server("cs")
        with patch("builtins.input",side_effect=["1","","1","yes","1","a"]), \
             patch.object(guide.subprocess,"run",return_value=Mock(returncode=0)) as remote:
            guide.check("cs",self.agent)
            remote.assert_not_called()
            guide.check("en",self.agent)
            self.assertEqual(remote.call_args.args[0][-1],"true")
            guide.check("cs",self.agent,True)
            args = remote.call_args.args[0]
            self.assertIn("2222",args)
            self.assertEqual(args[-2],"example.org")
            self.assertTrue(args[-1].startswith("docker version"))
            output.assert_called_with("✓ Docker je dostupný")

    def test_missing_dependencies(self,output):
        with patch.object(guide.shutil,"which",return_value=None):
            guide.dependencies("cs")
            output.assert_any_call("pkg install openssh")
