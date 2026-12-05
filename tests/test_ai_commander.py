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
