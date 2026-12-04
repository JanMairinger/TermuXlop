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
