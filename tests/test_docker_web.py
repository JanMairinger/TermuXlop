# SPDX-License-Identifier: GPL-3.0-only
from io import BytesIO
import unittest
from unittest.mock import Mock, patch, call
from termuxlop import docker_web as web, docker_list, docker

PROFILE = dict(name="Lab",host="example.org",user="demo",port=22)
ROW = dict(name="kuma",ports="127.0.0.1:3033->3001/tcp",state="running")


class WebTests(unittest.TestCase):
    def test_published_ports(self):
        self.assertEqual(web.bindings(ROW["ports"]+", 0.0.0.0:443->443/tcp, [::]:443->443/tcp"),
                         [(3033,3001),(443,443)])
        for field in ("3001/tcp","127.0.0.1:80->53/udp","127.0.0.1:70000->80/tcp",
                      "192.0.2.1:80->80/tcp","127.0.0.1:80->80/tcp;id"):
            self.assertEqual(web.bindings(field),[])

    @patch("builtins.print")
    def test_browser_and_cleanup(self,_):
        session = Mock(socket="/tmp/example")
        with patch("builtins.input",side_effect=["","1",KeyboardInterrupt]), \
             patch.object(web,"forward",return_value=True) as f,patch.object(web,"browser") as b:
            with self.assertRaises(KeyboardInterrupt):
                web.menu(PROFILE,ROW,"cs",session)
            b.assert_called_once_with("http://127.0.0.1:3033")
            self.assertEqual(f.call_args_list,[call(session,"forward",3033,3033),
                                               call(session,"cancel",3033,3033)])

    @patch("builtins.print")
    def test_cancel_and_failure(self,_):
        with patch.object(web,"forward",return_value=False) as f,patch.object(web,"browser") as b:
            with patch("builtins.input",side_effect=["",""]):
                web.menu(PROFILE,ROW,"en",Mock())
            f.assert_not_called()
            session = Mock()
            with patch("builtins.input",side_effect=["4033","1"]):
                web.menu(PROFILE,ROW,"en",session)
            f.assert_called_once_with(session,"forward",4033,3033)
            b.assert_not_called()

    def test_loopback_only(self):
        s = Mock(socket="/tmp/example",profile=PROFILE)
        with patch.object(web.subprocess,"run",return_value=Mock(returncode=0)) as run:
            self.assertTrue(web.forward(s,"forward",4033,3033))
            self.assertIn("127.0.0.1:4033:127.0.0.1:3033",run.call_args.args[0])
            with self.assertRaises(ValueError):
                web.forward(s,"forward","0.0.0.0:80",3033)

    def test_stream(self):
        out = BytesIO()
        stream = docker_list.SafeOutput(out)
        raw = "\x1b[36mČas\x1b[0m [\x1b[32mSERVER\x1b[0m] \x1b]0;title\x07OK\r\n[36 min]"
        for b in raw.encode():
            stream.write(bytes([b]))
        stream.finish()
        self.assertEqual(out.getvalue().decode(),"Čas [SERVER] OK\n[36 min]")
        self.assertEqual(docker.command_args(PROFILE,"live","kuma")[-1],
                         "docker logs --follow --tail 100 kuma")
