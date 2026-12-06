# SPDX-License-Identifier: GPL-3.0-only
import json
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termuxlop import infra_memory as m, ai_diagnostics as diag
P={"name":"Test","host":"192.0.2.1","user":"test","port":22,"key":""}
DOC={"schema":1,"servers":[{"name":"Test","containers":[{"name":"example-npm","image":"jc21/nginx-proxy-manager:2","state":"running"}]}]}
class GiteaTests(unittest.TestCase):
    def test_command(self):
        argv=m.gitea_args(P,"example/infra","main")
        self.assertIn("StrictHostKeyChecking=yes",argv)
        self.assertIn("BatchMode=yes",argv)
        self.assertEqual(shlex.split(argv[-1]),["docker","exec","-u","git","gitea","sh","-c",m.GITEA_READ_SCRIPT,"termuxlop","example/infra","main"])
        for repo,ref,container in [("../x","main","gitea"),("example/infra","main;id","gitea"),("example/infra","main","--help")]:
            with self.assertRaises(ValueError):
                m.gitea_args(P,repo,ref,container)
    def test_gitea_storage_path_is_case_insensitive_but_branch_is_not(self):
        argv = m.gitea_args(P, "Example/InfraCase", "TestBranch", "GiteaFixture")
        remote = shlex.split(argv[-1])
        self.assertEqual(remote[4], "GiteaFixture")
        self.assertEqual(remote[-2:], ["example/infracase", "TestBranch"])

    def test_sync_and_lookup(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"doc.json"
            with patch.object(diag,"capture",return_value=("OK","a"*40+"\n"+json.dumps(DOC))):
                result=m.sync_gitea(P,"example/infra",store=p)
            self.assertEqual(result["manifest"],DOC)
            self.assertEqual(result["commit"],"a"*40)
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
            self.assertEqual(m.documented_matches(result,"nginx proxy manager")[0][:2],("Test","example-npm"))
            before=p.read_bytes()
            for status,raw in [("TIMEOUT",""),("OK","bad\n{}"),("OK","a"*40+"\n{}")]:
                with patch.object(diag,"capture",return_value=(status,raw)):
                    with self.assertRaises(ValueError):
                        m.sync_gitea(P,"example/infra",store=p)
                self.assertEqual(p.read_bytes(),before)
