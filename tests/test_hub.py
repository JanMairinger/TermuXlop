# SPDX-License-Identifier: GPL-3.0-only
import os
import tempfile
import unittest
from unittest.mock import patch
from termuxlop import hub, tools, monitor, menus, dashboard_extra


class HubTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(name="Praha", user="dev", host="example.org", port=22, key="")
        self.key = monitor.identity(self.p)
        self.state = {}

    def record(self, t, status="ONLINE", cpu=10):
        data = dict(state=status, checked=t)
        if status=="ONLINE":
            data.update(cpu_pct=cpu,memory_pct=10,disk_pct=42,cpu_temp_c=51,
                        uptime=t,network_rx=t*1024,network_tx=t*2048)
        dashboard_extra.record(self.state,[self.p],{self.key:data})

    def test_group_favorite(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,{"XDG_CONFIG_HOME":root}), patch("builtins.print"):
            tools.write_profiles("servers",[dict(self.p,name="Zlin"),self.p])
            with patch("builtins.input",side_effect=["2","3","Česko","web, api","2","2","0"]):
                hub.servers("cs","hi-tech")
            entries = tools.read_profiles("servers")
            self.assertEqual(hub.filtered(entries,""),[1,0])
            self.assertEqual(hub.filtered(entries,"* čes API"),[1])
            self.assertEqual(monitor.identity(entries[1]),self.key)
            with patch("builtins.input",return_value=""):
                self.assertEqual(menus.edit_entry("servers","cs",entries[1]), entries[1])
            with patch("builtins.input",side_effect=["/*","1","2","1"]), patch.object(tools,"run") as run:
                hub.servers("cs","hi-tech")
                run.assert_called_once_with(tools.ssh_args(self.p))

    def test_metadata(self):
        for tags in (["bad\033"],"abc",["x"]*17):
            with self.assertRaises(ValueError):
                tools.ssh_profile(dict(self.p,tags=tags))

    def test_day(self):
        self.record(120,cpu=95)
        self.record(130)
        self.record(140,"TIMEOUT")
        self.record(145)
        history = self.state["day"][self.key]
        self.assertEqual(len(history),1)
        self.assertEqual(list(hub.hourly(history,160))[0],
            ("0–1 h",1,"95.0%","10.0%","42.0%","51.0°C","1.0 KiB/s","2.0 KiB/s"))
        self.record(120+86400)
        self.assertEqual(len(history),1)

    @patch.object(hub,"notify",return_value=True)
    def test_transitions(self,notify):
        self.record(1,"TIMEOUT")
        notify.assert_not_called()
        self.state["notifications"]=True
        self.record(2)
        self.record(3,cpu=81)
        self.record(4,cpu=85)
        self.record(5,cpu=95)
        self.record(6,"TIMEOUT")
        self.record(7,"TIMEOUT")
        self.record(8)
        self.assertEqual(notify.call_count,4)
        self.assertIn("OK",notify.call_args.args[0])

    @patch("builtins.print")
    def test_palette(self,_):
        with patch("builtins.input",side_effect=["hub","02","hub","13"]):
            self.assertEqual(hub.palette([("02","SSH"),("13","Server Hub")],"en","hi-tech"),"13")

    @patch("termuxlop.hub.shutil.which",return_value=None)
    def test_android_optional(self,_):
        self.assertFalse(hub.notify("test"))
