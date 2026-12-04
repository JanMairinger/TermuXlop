# SPDX-License-Identifier: GPL-3.0-only
import os
import unittest
from unittest.mock import patch
from termuxlop import bios, docker, docker_list

PROFILE=dict(name="Test",host="example.org",user="alice",port=22,key="")
ROW=dict(id="a"*64,name="web",state="running",status="Up (healthy)",image="nginx")

class BiosTests(unittest.TestCase):
    def test_plain_override(self):
        with patch.dict(os.environ, {"TERMUXLOP_PLAIN":"1"}):
            self.assertFalse(bios.available())

    def test_line_width(self):
        for width in (20,40,65,90):
            self.assertLessEqual(len(bios.row_line(ROW,0,width)),width)

    def test_inspect_excludes_secrets(self):
        args=docker.command_args(PROFILE,"inspect","a"*64)
        self.assertIn("RestartCount",args[-1])
        self.assertNotIn(".Config.Env",args[-1])
        self.assertNotIn(".Config.Cmd",args[-1])

    def test_container_stats(self):
        args=docker.command_args(PROFILE,"container_stats","a"*64)
        self.assertIn("NetIO",args[-1])
        self.assertIn("BlockIO",args[-1])

    def test_metadata(self):
        import json
        row=docker_list.parse_row(json.dumps(dict(ID="a"*64,Names="web",Ports="80/tcp",Networks="bridge")))
        self.assertEqual(row["ports"],"80/tcp")
        self.assertEqual(row["networks"],"bridge")

    def test_host_info(self):
        self.assertIn("NCPU",docker.command_args(PROFILE,"info")[-1])

    def test_navigation(self):
        class Keys:
            KEY_UP=1
            KEY_DOWN=2
            KEY_PPAGE=3
            KEY_NPAGE=4
            KEY_HOME=5
            KEY_END=6
        self.assertEqual(bios.move(0,Keys.KEY_UP,25,10,Keys),0)
        self.assertEqual(bios.move(4,Keys.KEY_NPAGE,25,10,Keys),14)
        self.assertEqual(bios.move(24,Keys.KEY_DOWN,25,10,Keys),24)
        self.assertEqual(bios.move(7,Keys.KEY_HOME,25,10,Keys),0)
        self.assertEqual(bios.move(7,Keys.KEY_END,25,10,Keys),24)
