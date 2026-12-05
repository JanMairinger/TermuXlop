# SPDX-License-Identifier: GPL-3.0-only
import io
import json
import shlex
import unittest
from unittest.mock import patch
from termuxlop import data_ui, docker, docker_list, docker_views

PROFILE = dict(name="Test",host="example.org",user="alice",port=22,key="")

class DataUITests(unittest.TestCase):
    def test_width_and_control_characters(self):
        for width in (4,20,40,65,100):
            with patch.dict("os.environ",{"NO_COLOR":"1"}):
                result=data_ui.render("Test",("Name","Value"),[("a\x1b","long_"*30)],"matrix",width)
            self.assertNotIn("\x1b",result)
            self.assertTrue(all(len(line)<=width for line in result.splitlines()))
            self.assertIn("Name",result)
    def test_docker_stats(self):
        title,headers,rows=docker_views.view("stats",[json.dumps({"Name":"web","CPUPerc":"12%","MemUsage":"1 GiB"})],"cs")
        self.assertEqual(rows[0][:3],("web","12%","1 GiB"))
        self.assertIsNone(rows[0][-1])
    def test_compose_array(self):
        _,_,rows=docker_views.view("compose",['[{"Name":"web","Status":"running(1)","ConfigFiles":"a.yml,b.yml"}]'],"en")
        self.assertEqual(rows,[("web","running(1)","a.yml,b.yml")])
    def test_version_allowlist(self):
        _,_,rows=docker_views.view("version",['{"Client":{"Version":"29","Other":"hidden"},"Server":null}'],"en")
        self.assertEqual(rows,[("Client / Version","29"),("Server","N/A")])
    def test_prompt_passthrough(self):
        out=io.BytesIO()
        lines=docker_list.consume(io.BytesIO(b"[sudo] password:\r\nTXLP:hello\r\nTXLP:hello\r\n"),out,docker_views.parse_line)
        self.assertEqual(lines,["hello","hello"])
        self.assertIn(b"password:",out.getvalue())
    def test_read_only_wrapper(self):
        with patch("termuxlop.docker.docker_list.capture",return_value=['{"Name":"web"}']) as capture, patch("termuxlop.data_ui.browse"):
            docker.show_result(PROFILE,"stats","en","matrix",sudo=True)
            cmd=shlex.split(capture.call_args.args[0][-1])
            self.assertEqual(cmd[:4],["sudo","--","docker","stats"])
            self.assertIn("TXLP:{{json .}}",cmd)
    def test_mutation_not_wrapped(self):
        with patch("termuxlop.docker.execute",return_value=0) as execute:
            docker.show_result(PROFILE,"restart","en","matrix","a"*64,confirmed=True)
            execute.assert_called_once_with(PROFILE,"restart","a"*64,False,True,None)
    def test_invalid_result(self):
        with self.assertRaises(ValueError):
            docker_views.view("images",["not json"],"en")

    def test_compose_wrapper(self):
        with patch("termuxlop.docker.docker_list.capture",return_value=['[]']) as capture, patch("termuxlop.data_ui.browse"):
            docker.show_result(PROFILE,"compose","en","matrix",sudo=True)
            cmd=shlex.split(capture.call_args.args[0][-1])
            self.assertEqual(cmd[:2],["sh","-c"])
            self.assertEqual(cmd[4:8],["sudo","--","docker","compose"])
            self.assertEqual(cmd[-2:],["--format","json"])

    def test_network_results(self):
        from termuxlop.network_views import network_rows
        rows=network_rows("1","example.org",None,0,
                          ["4 packets transmitted, 4 received, 0% packet loss, time 3000ms",
                           "rtt min/avg/max/mdev = 1.0/2.0/3.0/0.4 ms"],"cs")
        self.assertIn(("Ztráta paketů","0%"),rows)
        self.assertIn(("RTT avg","2.0 ms"),rows)
        rows=network_rows("2","example.org",None,0,["192.0.2.1","2001:db8::1"],"en")
        self.assertIn(("IPv6","2001:db8::1"),rows)
        rows=network_rows("4",None,None,1,["Permission denied"],"en")
        self.assertIn(("Result","ERROR"),rows)
        self.assertIn(("Diagnostic","Permission denied"),rows)
