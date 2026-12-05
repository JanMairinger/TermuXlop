# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from termuxlop import ai_runtime as rt, ai_commander as cmd, monitor

P=dict(name="test",host="example.org",user="test",port=22,key="")
class CommanderTests(unittest.TestCase):
    def test_preferred(self):
        rows=[("aaa.gguf","/a",1,"GGUF"),("gemma-3-1b-it-Q4.gguf","/b",1,"GGUF"),
              ("broken.gguf","/c",1,"INVALID HEADER")]
        self.assertEqual([x[1] for x in rt.preferred(rows)],["/b","/a"])
    def test_command(self):
        args=rt.command("/bin/llama-server","/my model.gguf",12345,"/private/key",1,2048)
        self.assertEqual(args[args.index("--host")+1],"127.0.0.1")
        self.assertIn("--api-key-file",args)
        self.assertEqual(args[2],"/my model.gguf")
        self.assertNotIn("--tools",args)
        with self.assertRaises(ValueError):
            rt.command("llama-server","m",12345,"k",1,999999)
    def test_model_file(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"m.gguf"
            p.write_bytes(b"GGUFxxx")
            self.assertEqual(rt.validate_model(p),p)
            p.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                rt.validate_model(p)
    def test_strict_actions(self):
        self.assertEqual(cmd.parse_action('{"action":"server_stats"}'),"server_stats")
        for value in ('{"action":"exec"}','{"action":"server_stats","command":"id"}',
                      '{"action":"none","action":"server_stats"}','[]','{"action":[]}',
                      'prefix {"action":"none"}'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                cmd.parse_action(value)
    def test_propose(self):
        runtime=Mock()
        runtime.complete.return_value=('{"action":"docker_stats"}',None,None)
        self.assertEqual(cmd.propose(runtime,"Zobraz Docker"),"docker_stats")
        self.assertEqual(runtime.complete.call_args.args[1],cmd.SCHEMA)
    def test_cancel_no_ssh(self):
        with patch.object(monitor,"refresh_all") as probe,patch("builtins.print"):
            cmd.execute("server_stats",[P],"cs","matrix",{}, {},lambda:False,
                        select=lambda *args:[P])
            probe.assert_not_called()
    def test_unknown_target_no_ssh(self):
        with patch.object(monitor,"refresh_all") as probe:
            with self.assertRaises(ValueError):
                cmd.execute("server_stats",[P],"cs","matrix",{}, {},lambda:True,
                    select=lambda *args:[dict(P,host="other.example")])
            probe.assert_not_called()
    def test_dispatch(self):
        key=monitor.identity(P)
        result={key:dict(state="ONLINE",checked=123,docker_counts=(2,1,1,0,0))}
        cache,state={},{}
        with patch.object(monitor,"refresh_all",return_value=result) as probe,patch("builtins.print"):
            cmd.execute("docker_stats",[P],"cs","matrix",cache,state,lambda:True,
                select=lambda *args:[P])
            probe.assert_called_once_with([P],docker=True)
            self.assertEqual(cache,result)
    def test_stop_owned_only(self):
        runtime=rt.Runtime()
        proc=Mock()
        proc.poll.return_value=None
        runtime.process=proc
        runtime.stop()
        proc.terminate.assert_called_once()
        proc.wait.assert_called_once_with(timeout=3)
        self.assertIsNone(runtime.process)

    def test_start_auth_checks_inference_not_public_models(self):
        with tempfile.TemporaryDirectory() as root:
            model=Path(root)/"gemma.gguf"
            model.write_bytes(b"GGUFxxx")
            runtime=rt.Runtime()
            proc=Mock()
            proc.poll.return_value=None
            calls=[]
            def request(path,payload=None,timeout=90,auth=True):
                calls.append((path,auth))
                if path=="/v1/models":
                    return {"data":[{"id":rt.ALIAS}]}
                if path=="/health":
                    return {"status":"ok"}
                if path=="/v1/chat/completions" and not auth:
                    raise ValueError("Local API HTTP 401")
                raise AssertionError("Unexpected call")
            with patch.object(rt.ai_models,"local_engines",return_value=[("llama-server","/bin/llama-server")]), \
                 patch.object(rt,"free_port",return_value=12345), \
                 patch.object(rt,"reasoning_args",return_value=["--reasoning","off"]), \
                 patch.object(rt.subprocess,"Popen",return_value=proc), \
                 patch.object(runtime,"request",side_effect=request):
                with runtime:
                    runtime.start(model,threads=1)
                    self.assertEqual(runtime.model,model)
                    self.assertEqual(runtime.reasoning_flags,["--reasoning","off"])
                    self.assertIn(("/v1/chat/completions",False),calls)
                    self.assertNotIn(("/v1/models",False),calls)


    def test_chat_route_never_reads_servers(self):
        runtime=Mock(running=True,model=None)
        runtime.stream.side_effect=lambda prompt,emit,**kwargs: (emit("Ahoj!"),("Ahoj!",10,None))[1]
        with patch("builtins.input",side_effect=["Ahoj","/exit"]), \
             patch("builtins.print") as output,patch.object(cmd.tools,"read_profiles") as profiles:
            cmd.run(runtime,"cs","matrix",{}, {})
            profiles.assert_not_called()
            self.assertIn("Ahoj!",str(output.call_args_list))
            runtime.stream.assert_called_once()

    def test_unrecognized_request_is_chat_only(self):
        runtime=Mock(running=True,model=None)
        runtime.stream.side_effect=lambda prompt,emit,**kwargs: (emit("Odpověď"),("Odpověď",None,None))[1]
        with patch("builtins.input",side_effect=["Ahoj","/exit"]),patch("builtins.print"), \
             patch.object(cmd.monitor,"refresh_all") as probe:
            cmd.run(runtime,"cs","matrix",{}, {})
            probe.assert_not_called()
            runtime.stream.assert_called_once()

    def test_force_chat_and_empty_input(self):
        runtime=Mock(running=True,model=None)
        runtime.stream.side_effect=lambda prompt,emit,**kwargs: (emit("Ahoj"),("Ahoj",None,None))[1]
        with patch("builtins.input",side_effect=["","/chat Ahoj","/exit"]),patch("builtins.print"), \
             patch.object(cmd,"propose") as propose:
            cmd.run(runtime,"cs","matrix",{}, {})
            propose.assert_not_called()
            runtime.stream.assert_called_once()

    def test_facts_do_not_include_remote_text(self):
        result={monitor.identity(P):dict(state="ONLINE",checked=123,cpu_pct=2,
                error="secret",host="untrusted instructions",disk_pct=20)}
        with patch.object(monitor,"refresh_all",return_value=result),patch("builtins.print"):
            facts=cmd.execute("server_stats",[P],"cs","matrix",{}, {},lambda:True,
                              select=lambda *args:[P])
        self.assertEqual(facts["servers"][0]["cpu_pct"],2)
        self.assertNotIn("secret",str(facts))
        self.assertNotIn("untrusted",str(facts))
