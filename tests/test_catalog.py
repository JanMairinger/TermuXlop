# SPDX-License-Identifier: GPL-3.0-only
import shlex
import unittest
from unittest.mock import patch, Mock
from termuxlop import catalog, docker

PROFILE = dict(name="Lab",host="example.org",user="test",port=2222,key="")


class CatalogTests(unittest.TestCase):
    def test_templates(self):
        for key,spec in catalog.IMAGES.items():
            args = catalog.plan(key,"demo",spec.default,False)
            self.assertEqual(args[-1],spec.image)
            self.assertIn(f"127.0.0.1:{spec.default}:{spec.port}",args)
            self.assertEqual(args.count("--mount"),len(spec.volumes))
            self.assertNotIn("--privileged",args)
            self.assertNotIn("--volume",args)
        self.assertNotEqual(catalog.plan("kuma","demo",3001,True),catalog.plan("kuma","demo",3001,True))

    def test_reject_invalid(self):
        for key,name,port in (("other","demo",80),("nginx","--help",80),("nginx","demo;id",80),
                              ("kuma","demo","80:80"),("nginx","demo",0),("httpd","demo",65536)):
            with self.assertRaises(ValueError):
                catalog.plan(key,name,port,False)

    def invoke(self,answers,code=0):
        session = Mock()
        session.options.return_value = ["-S","/tmp/demo"]
        with patch.object(catalog.bios,"choose",return_value=(False,None)), \
             patch("builtins.input",side_effect=answers),patch("builtins.print") as output, \
             patch.object(catalog.docker_list,"safe_run",return_value=code) as run, \
             patch.object(catalog.docker_list,"capture",return_value=[dict(name="demo",state="running",status="Up")]) as capture:
            catalog.menu(PROFILE,"cs","hi-tech",True,session)
            return run,capture,output

    def test_cancel(self):
        for answers in (["0"],["1","","","",""],["4","","","","ano"]):
            run,capture,_ = self.invoke(answers)
            run.assert_not_called()
            capture.assert_not_called()

    def test_confirm_exact_preview(self):
        run,capture,out = self.invoke(["4","demo","9000","a","ANO"])
        run.assert_called_once()
        args = run.call_args.args[0]
        self.assertIn("/tmp/demo",args)
        self.assertEqual(args[-2],"example.org")
        self.assertEqual(shlex.split(args[-1])[:4],["sudo","--","docker","run"])
        self.assertIn("127.0.0.1:9000:3001",args[-1])
        self.assertIn("unless-stopped",args[-1])
        out.assert_any_call(args[-1])
        capture.assert_called_once()

    def test_failure_no_retry(self):
        run,capture,_ = self.invoke(["1","","","","ANO"],125)
        run.assert_called_once()
        capture.assert_not_called()

    def test_menu(self):
        with patch.object(docker.tools,"read_profiles",return_value=[PROFILE]), \
             patch("builtins.input",side_effect=["1","n","n","14","0"]),patch("builtins.print"), \
             patch.object(docker.bios,"choose",return_value=(False,None)),patch.object(catalog,"menu",return_value=False) as menu:
            docker.menu("cs","hi-tech")
            menu.assert_called_once_with(PROFILE,"cs","hi-tech",False,None)
