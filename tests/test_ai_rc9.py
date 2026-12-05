# SPDX-License-Identifier: GPL-3.0-only
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from termuxlop import ai_runtime as rt, ai_router as router, ai_diagnostics as diag, ai_commander as cmd, monitor

HP=dict(name="HP-server",host="192.0.2.3",user="test",port=22,key="")
class Rc9Tests(unittest.TestCase):
    def test_sse(self):
        chunks=[{"choices":[{"delta":{"reasoning_content":"hidden","content":"Ahoj "}}]},
                {"choices":[{"delta":{"content":"světe"}}]},
                {"choices":[{"delta":{},"finish_reason":"stop"}],"timings":{"predicted_per_second":10}},
                {"choices":[],"usage":{"completion_tokens":2}}]
        raw=b"".join(b"data: "+json.dumps(x).encode()+b"\n\n" for x in chunks)+b"data: [DONE]\n\n"
        out=[]
        self.assertEqual(rt.read_stream(io.BytesIO(raw),out.append,time.monotonic()+2),("Ahoj světe",10,2))
        self.assertEqual(out,["Ahoj ","světe"])
        with self.assertRaises(ValueError):
            rt.read_stream(io.BytesIO(raw[:50]),out.append,time.monotonic()+2)
    def test_quick(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            gemma=p/"gemma-3-1b-it-Q4.gguf"
            other=p/"other.gguf"
            for m in (gemma,other):
                m.write_bytes(b"GGUFx")
            pref=p/"pref.json"
            self.assertEqual(rt.quick_model(p,pref),gemma)
            rt.remember_model(other,pref)
            self.assertEqual(rt.quick_model(p,pref),other)
            other.unlink()
            with self.assertRaises(OSError):
                rt.quick_model(p,pref)
    def test_routes(self):
        for text,action in [
            ("Zobraz všechny připojené disky na HP","disk_list"),
            ("Ukaž procesy na HP","process_list"),
            ("Zobraz síťová rozhraní na HP","network_list"),
            ("Ukaž seznam kontejnerů na HP","docker_list"),
            ("Zobraz vytížení Docker kontejnerů na HP","docker_usage"),
            ("A RAM?","server_stats"),("A Docker?","docker_stats"),
            ("Smaž Docker kontejner na HP","none"),
        ]:
            self.assertEqual(router.route(text),action,text)
    def test_fixed_commands(self):
        import shlex
        for action in diag.COMMANDS:
            a=diag.args(HP,action)
            self.assertIn("BatchMode=yes",a)
            self.assertIn("StrictHostKeyChecking=yes",a)
            self.assertEqual(shlex.split(a[-1]),["env","LC_ALL=C",*diag.COMMANDS[action]])
            self.assertNotIn("sudo",a[-1])
        with self.assertRaises(ValueError):
            diag.args(HP,"rm")
    def test_parsers(self):
        self.assertEqual(diag.parse("disk_list","Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/sda 100 30 70 30% /data\n"),([("/data","100","30","70","30%")],1))
        self.assertEqual(diag.parse("process_list","PID COMMAND %CPU %MEM\n1 systemd 0.1 0.2\n"),([("1","systemd","0.1","0.2")],1))
        self.assertEqual(diag.parse("docker_list","web\trunning\tUp 1h\n"),([("web","running","Up 1h")],1))
        self.assertEqual(diag.parse("network_list","Inter-| Receive | Transmit\n face |bytes\n eth0: 1 0 0 0 0 0 0 0 2 0 0 0 0 0 0 0\n"),([("eth0","1","2")],1))
        with self.assertRaises(ValueError):
            diag.parse("docker_list","broken")
    def test_diagnostics_confirmation(self):
        with patch.object(diag,"display",return_value=("OK",2,2)) as display,patch("builtins.print"):
            sel=lambda *args:[HP]
            cmd.execute("disk_list",[HP],"cs","matrix",{}, {},lambda:False,select=sel)
            display.assert_not_called()
            facts=cmd.execute("disk_list",[HP],"cs","matrix",{}, {},lambda:True,select=sel)
            self.assertEqual(cmd.summarize(facts,"cs"),"HP-server: OK | 2/2")
    def test_named_summary_missing_docker(self):
        self.assertEqual(cmd.summarize({"servers":[{"name":"HP-server","server_number":1,"ssh":"ONLINE","docker":None}]},"cs"),"HP-server: SSH ONLINE | Docker N/A")
