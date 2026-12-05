# SPDX-License-Identifier: GPL-3.0-only
import unittest
import shlex
import subprocess
from unittest.mock import patch
from termuxlop import dashboard_live as live, monitor, config

P=dict(name="Test",host="example.org",user="test",port=22,key="")
class LiveTests(unittest.TestCase):
    def test_intervals(self):
        state={}
        with patch("termuxlop.dashboard_live.time.monotonic",return_value=100):
            for interval in (5,15,30,60,0):
                live.cycle(state)
                self.assertEqual(state["auto"],interval)
                self.assertFalse(live.due(state,99))
                self.assertEqual(live.due(state,100+interval),bool(interval))
    def test_history_and_missing(self):
        state={}
        for i in range(70):
            live.record(state,"x",dict(state="ONLINE",checked=i,cpu_pct=i))
        self.assertEqual(len(state["history"]["x"]),60)
        live.record(state,"x",dict(state="AUTH",checked=70,cpu_pct=99))
        self.assertTrue(live.spark(state["history"]["x"],"cpu_pct",10).endswith("."))
        self.assertEqual(live.spark([{"cpu_pct":0}],"cpu_pct",10),"▁")
    def test_rates(self):
        a=dict(uptime=10,network_rx=100,network_tx=200)
        b=dict(uptime=20,network_rx=1100,network_tx=400)
        self.assertEqual(live.rates([a,b]),(100,20))
        self.assertEqual(live.rates([b,a]),(None,None))
        self.assertEqual(live.rates([a,dict(b,network_rx=0)]),(None,20))
    def test_parse(self):
        data=monitor.parse("TXMON:network=100 200\nTXMON:cpu_temp=42000\nTXMON:docker=5 3 1 1 1\nTXMON:done=1\n")
        self.assertEqual(data["docker_counts"],(5,3,1,1,1))
        self.assertEqual(data["cpu_temp_c"],42)
        self.assertEqual(data["network_tx"],200)
        self.assertIsNone(monitor.parse("TXMON:docker=1 2 0 0 0\nTXMON:done=1\n")["docker_counts"])
    def test_optional_docker_and_shell_syntax(self):
        for enabled in (False,True):
            script=shlex.split(monitor.args(P,docker=enabled)[-1])[-1]
            self.assertEqual("docker ps" in script,enabled)
            self.assertNotIn("sudo",script)
            subprocess.run(["sh","-n"],input=script,text=True,check=True)
    def test_theme(self):
        self.assertEqual(config.validate(dict(config.DEFAULT,theme="award-bios"))["theme"],"award-bios")
