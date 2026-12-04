# SPDX-License-Identifier: GPL-3.0-only
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from termuxlop import docker_ui as ui

def row(state="running", status="Up 2 weeks", name="a-very-long-container-name"):
    return {"id":"a"*64, "name":name, "state":state, "status":status, "image":"nginx"}

class DockerUITests(unittest.TestCase):
    def test_health(self):
        for text, expected in (("Up 2 weeks (healthy)", "HEALTHY"),
                               ("Up 2 weeks (unhealthy)", "UNHEALTHY"),
                               ("Up 2 weeks (health: starting)", "STARTING"),
                               ("Up 2 weeks", "RUNNING")):
            self.assertEqual(ui.status(row(status=text))[0], expected)
        self.assertEqual(ui.status(row("exited", "Exited (0)"))[0], "EXITED")

    def test_counts(self):
        rows = [row(), row(status="Up (healthy)"), row(status="Up (unhealthy)"), row("exited", "Exited (0)")]
        self.assertEqual(ui.counts(rows), dict(total=4, running=3, exited=1, healthy=1, unhealthy=1))

    def test_width(self):
        with patch.dict("os.environ", {"NO_COLOR":"1"}):
            for width in (20, 32, 48, 65, 80):
                result = ui.table([row(), row(name="x"*200)], "cs", width=width)
                self.assertTrue(all(len(line)<=width for line in result.splitlines()))
                self.assertIn("RUNNING", result)

    def test_pagination(self):
        rows = [row(name=f"web-{i}") for i in range(25)]
        result = ui.table(rows, "en", page=2, size=10, width=65)
        self.assertIn("21", result)
        self.assertIn("web-24", result)
        self.assertNotIn("web-10", result)
        self.assertIn("Page 3/3", result)

    def test_select_full_id(self):
        rows = [row(name="first"), dict(row(name="second"), id="b"*64)]
        with patch("builtins.input", return_value="2"), redirect_stdout(io.StringIO()):
            self.assertEqual(ui.browse(rows, "cs", "ice-blue", True)["id"], "b"*64)

    def test_cancel(self):
        with patch("builtins.input", return_value="0"), redirect_stdout(io.StringIO()):
            self.assertIsNone(ui.browse([row()], "cs", "ice-blue", True))

    def test_sanitize_and_truncate(self):
        self.assertEqual(ui.fit("abcdef", 4), "abc…")
        self.assertEqual(ui.fit("a\n界", 3), "a??")
