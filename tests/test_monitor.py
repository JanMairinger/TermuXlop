# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
import subprocess
import sys
from termuxlop import monitor, control

P=dict(name="Example",host="example.org",user="alice",port=22,key="")
DATA="""TXMON:host=linux
TXMON:cores=4
TXMON:uptime=90000
TXMON:memory=1000 400
TXMON:swap=0 0
TXMON:disk=1000 300 600
TXMON:cpu=100 50 200 120
TXMON:done=1
"""

class MonitorTests(unittest.TestCase):
    def test_metrics(self):
        r=monitor.parse(DATA)
        self.assertEqual(r["memory_pct"],60.0)
        self.assertEqual(r["cpu_pct"],30.0)
        self.assertEqual(r["disk_pct"],33.3)
        self.assertIsNone(r["swap_pct"])
        self.assertEqual(r["cores"],4)

    def test_missing(self):
        r=monitor.parse("TXMON:done=1\n")
        self.assertIsNone(r["cpu_pct"])
        self.assertIsNone(r["disk_pct"])
        self.assertEqual(monitor.pct(None),"N/A")

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            monitor.parse("TXMON:cpu=1 2 3 4")

    def test_counter_reset(self):
        self.assertIsNone(monitor.parse("TXMON:cpu=200 100 100 50\nTXMON:done=1")["cpu_pct"])

    def test_ssh_modes(self):
        batch=monitor.args(P)
        self.assertIn("BatchMode=yes",batch)
        self.assertIn("StrictHostKeyChecking=yes",batch)
        self.assertNotIn("BatchMode=yes",monitor.args(P,True))
        self.assertNotIn("sudo",batch[-1])

    @patch("termuxlop.monitor.shutil.which",return_value="/bin/ssh")
    @patch("termuxlop.monitor.capture_metrics")
    def test_probe(self,run,which):
        run.return_value=subprocess.CompletedProcess([],0,DATA,"")
        self.assertEqual(monitor.probe(P)["state"],"ONLINE")
        run.return_value=subprocess.CompletedProcess([],255,"","Permission denied")
        self.assertEqual(monitor.probe(P)["state"],"AUTH")
        run.side_effect=subprocess.TimeoutExpired("ssh",15)
        self.assertEqual(monitor.probe(P)["state"],"TIMEOUT")

    def test_capture_small_output(self):
        result = monitor.capture_metrics([sys.executable, "-c",
            "import sys; print('ok'); print('diagnostic', file=sys.stderr)"])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "ok\n")
        self.assertEqual(result.stderr, "diagnostic\n")

    def test_capture_limits(self):
        for stream in ("stdout", "stderr"):
            with self.subTest(stream=stream), patch.object(monitor, "OUTPUT_LIMIT", 128):
                with self.assertRaisesRegex(ValueError, "exceeds limit"):
                    monitor.capture_metrics([sys.executable, "-c",
                        "import sys; sys." + stream + ".write('x'*8192)"])

    def test_interactive_stdout_limit(self):
        with patch.object(monitor, "OUTPUT_LIMIT", 128):
            with self.assertRaisesRegex(ValueError, "exceeds limit"):
                monitor.capture_metrics([sys.executable, "-c", "print('x'*8192)"], True)

    def test_capture_timeout_reaps_child(self):
        real_popen = subprocess.Popen
        children = []
        def start(*args, **kwargs):
            proc = real_popen(*args, **kwargs)
            children.append(proc)
            return proc
        with patch.object(monitor, "BATCH_TIMEOUT", 0.2), patch.object(monitor.subprocess, "Popen", side_effect=start):
            with self.assertRaises(subprocess.TimeoutExpired):
                monitor.capture_metrics([sys.executable, "-c", "import time; time.sleep(10)"])
        self.assertEqual(len(children), 1)
        self.assertIsNotNone(children[0].poll())

    def test_no_fake_metrics(self):
        self.assertIn("N/A",control.metric_row(P,{},65))
        self.assertIn("NOT CHECKED",control.metric_row(P,{},65))

    def test_tabs(self):
        self.assertEqual(len(control.tabs("cs")),6)
        self.assertIn(("12","Správce AI modelů"),dict(control.tabs("cs"))["AI"])

    def test_refresh(self):
        with patch("termuxlop.monitor.probe",return_value={"state":"ONLINE"}):
            self.assertEqual(monitor.refresh_all([P])[monitor.identity(P)]["state"],"ONLINE")
