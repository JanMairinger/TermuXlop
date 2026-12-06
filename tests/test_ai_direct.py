# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import Mock,patch
from termuxlop import ai_router as router, ai_commander as cmd, ai_runtime as rt, monitor

HP=dict(name="HP-server",host="192.0.2.3",user="test",port=22,key="")
VPS=dict(name="Forpsi",host="192.0.2.1",user="test",port=22,key="")
class DirectTests(unittest.TestCase):
    def test_routes(self):
        for text,action in [
            ("Zobraz vytížení všech serverů.","all_servers"),
            ("Kolik Docker kontejnerů běží na HP serveru?","docker_stats"),
            ("Zobraz Docker všech serverů","all_docker"),
            ("Zobraz počet všech kontejnerů na HP serveru","docker_stats"),
            ("Zobraz informace o mém mobilu","local_system"),
            ("Ukaž seznam serverů","list_servers"),
            ("Show CPU usage of all servers","all_servers"),
            ("Co je Docker?","chat"),
            ("Ahoj","chat"),
            ("Restartuj Docker na HP","none"),
            ("Nainstaluj Uptime Kuma","none"),
            ("Nezobraz CPU serveru","chat"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(router.route(text),action)
    def test_targets(self):
        self.assertEqual(router.target_matches("CPU na HP",[HP,VPS]),[HP])
        self.assertEqual(router.target_matches("HP-server",[HP,VPS]),[HP])
        self.assertEqual(router.target_matches("Forpsi",[HP,VPS]),[VPS])
        self.assertEqual(len(router.target_matches("HP",[HP,dict(HP,name="HP-test")])),2)
    def test_reasoning_flags(self):
        for help_text,flags in [("--reasoning [on|off|auto]",["--reasoning","off"]),
            ("--reasoning-budget N",["--reasoning-budget","0"]),("older",[])]:
            with patch.object(rt.subprocess,"run",return_value=Mock(stdout=help_text)):
                self.assertEqual(rt.reasoning_args("llama-server"),flags)
    def test_request_disables_thinking(self):
        r=rt.Runtime()
        with patch.object(r,"request",return_value={"choices":[{"message":{"content":"Ahoj"}}]}) as request:
            self.assertEqual(r.complete("Ahoj")[0],"Ahoj")
            self.assertEqual(request.call_args.args[1]["chat_template_kwargs"],{"enable_thinking":False})
    def test_real_request_uses_both_without_model(self):
        runtime=Mock(running=True,model=None)
        result={monitor.identity(p):dict(state="ONLINE",checked=123,cpu_pct=2,memory_pct=19,disk_pct=72) for p in (HP,VPS)}
        with patch("builtins.input",side_effect=["Zobraz vytížení všech serverů.","a","/exit"]), \
             patch("builtins.print") as output,patch.object(cmd.tools,"read_profiles",return_value=[HP,VPS]), \
             patch.object(cmd.monitor,"refresh_all",return_value=result) as probe:
            cmd.run(runtime,"cs","matrix",{}, {})
            probe.assert_called_once_with([HP,VPS],docker=False)
            runtime.complete.assert_not_called()
            self.assertIn("NAMĚŘENÝ SOUHRN",str(output.call_args_list))
    def test_named_target_and_cancel(self):
        runtime=Mock(running=True,model=None)
        with patch("builtins.input",side_effect=["Kolik Docker kontejnerů běží na HP serveru?","n","/exit"]), \
             patch("builtins.print"),patch.object(cmd.tools,"read_profiles",return_value=[HP,VPS]), \
             patch.object(cmd.monitor,"refresh_all") as probe,patch.object(cmd.menus,"index_for") as select:
            cmd.run(runtime,"cs","matrix",{}, {})
            select.assert_not_called()
            probe.assert_not_called()
            runtime.complete.assert_not_called()
    def test_summary_never_claims_general_health(self):
        facts={"servers":[{"server_number":1,"ssh":"ONLINE","cpu_pct":2,"memory_pct":19,"disk_pct":72}]}
        self.assertEqual(cmd.summarize(facts,"cs"),"Server 1: SSH ONLINE | CPU 2% | RAM 19% | DSK 72%")
