# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch,Mock
from termuxlop import ai_router as r, ai_discovery as d, ai_diagnostics as diag, ai_commander as cmd
P=dict(name="Forpsi",host="192.0.2.1",user="test",port=22,key="")
H=dict(name="HP-server",host="192.0.2.3",user="test",port=22,key="")

class DiscoveryTests(unittest.TestCase):
    def test_routes(self):
        for question,term in [
            ("Na jakém serveru běží Nginx Proxy Manager?","nginx proxy manager"),
            ("Kde běží Ghost?","ghost"),
            ("Na kterém serveru běží Ollama?","ollama"),
            ("Which server runs WordPress?","wordpress"),
            ("Where is Gitea running?","gitea"),
            ("Najdi aplikaci Nextcloud na všech serverech","nextcloud")]:
            self.assertEqual(r.service_term(question),term)
            self.assertEqual(r.route(question),"service_find")
        self.assertEqual(r.route("Co je Nginx Proxy Manager?"),"chat")
        self.assertEqual(r.route("Restartuj Nginx Proxy Manager"),"none")
    def test_match(self):
        self.assertTrue(d.match("nginx proxy manager",("xlop-npm","other","running","Up")))
        self.assertTrue(d.match("npm",("proxy","jc21/nginx-proxy-manager:2","running","Up")))
        self.assertTrue(d.match("ghost",("web","ghost:5","exited","Exited")))
        self.assertFalse(d.match("ghost",("ghostwriter","other","running","Up")))
        self.assertFalse(d.match("ghost",("other","other","running","ghost")))
    def test_partial(self):
        with patch.object(diag,"query",return_value=("OK",[("npm","x","running","Up")],201)):
            result=d.inspect(P,"npm")
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["matches"]),1)
        with patch.object(diag,"query",return_value=("TIMEOUT",[],None)):
            result=d.inspect(H,"npm")
        self.assertFalse(result["complete"])
    def test_discovery_cancel_and_dispatch(self):
        with patch.object(d,"display",return_value={"service_search":{"running":1,"other":0,"complete":True,"hosts":2}}) as show,patch("builtins.print"):
            cmd.execute("service_find",[P,H],"cs","matrix",{}, {},lambda:False,lookup="npm")
            show.assert_not_called()
            result=cmd.execute("service_find",[P,H],"cs","matrix",{}, {},lambda:True,lookup="npm")
            show.assert_called_once_with([P,H],"npm","cs","matrix")
            self.assertIn("1",cmd.summarize(result,"cs"))
    def test_live_question_no_inference(self):
        runtime=Mock(running=True,model=None)
        with patch("builtins.input",side_effect=["Na jakém serveru běží Nginx Proxy Manager?","a","/exit"]), \
             patch("builtins.print"),patch.object(cmd.tools,"read_profiles",return_value=[P,H]), \
             patch.object(d,"display",return_value={"service_search":{"running":1,"other":0,"complete":True,"hosts":2}}) as show:
            cmd.run(runtime,"cs","matrix",{}, {})
            show.assert_called_once_with([P,H],"nginx proxy manager","cs","matrix")
            runtime.stream.assert_not_called()
            runtime.complete.assert_not_called()
