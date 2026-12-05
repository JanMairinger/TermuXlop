# SPDX-License-Identifier: GPL-3.0-only
import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termuxlop import infra_memory as m, ai_diagnostics as diag

P={"name":"Test","host":"192.0.2.1","user":"test","port":22,"key":""}
ROW={"name":"web","image":"nginx:stable","state":"running"}
DOC={"schema":1,"servers":[{"name":"Test","containers":[ROW]}]}

class InfraTests(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(m.validate_manifest(DOC),DOC)
        for doc in (dict(DOC,command="id"),{"schema":True,"servers":[]},
                    {"schema":1,"servers":[{"name":"Test","containers":[dict(ROW,secret="x")]}]},
                    {"schema":1,"servers":[{"name":"Test","containers":[dict(ROW,image="https://user:pass@example.org")]}]}):
            with self.assertRaises(ValueError):
                m.validate_manifest(doc)
    def test_refresh_and_export(self):
        with tempfile.TemporaryDirectory() as root:
            a,b=Path(root)/"observed.json",Path(root)/"export.json"
            with patch.object(diag,"query",return_value=("OK",[("web","nginx:stable","running","Up")],1)):
                snapshot=m.refresh([P],a)
            self.assertTrue(snapshot["servers"][0]["complete"])
            self.assertEqual(a.stat().st_mode & 0o777,0o600)
            m.export_observed(snapshot,b)
            self.assertEqual(json.loads(b.read_text()),DOC)
            snapshot["servers"][0]["complete"]=False
            with self.assertRaises(ValueError):
                m.export_observed(snapshot,b)
    def test_pinned_github(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"doc.json"
            sha="a"*40
            with patch.object(m,"get_gh",side_effect=[sha,base64.b64encode(json.dumps(DOC).encode()).decode()]) as get:
                result=m.sync("example/infra","main",p)
            self.assertEqual(result["manifest"],DOC)
            self.assertEqual(result["commit"],sha)
            self.assertEqual(get.call_args_list[1].args[0],"repos/example/infra/contents/infrastructure.json?ref="+sha)
            self.assertEqual(m.gh_args("repos/example/infra/commits/main",".sha")[:6],["gh","api","--hostname","github.com","--method","GET"])
    def test_compare(self):
        observed={"servers":[{"name":"Test","complete":True,"containers":[]}]}
        documented={"manifest":DOC}
        self.assertEqual(m.compare(observed,documented)[0][2],"NOT OBSERVED")
        observed["servers"][0]["complete"]=False
        self.assertEqual(m.compare(observed,documented)[0][2],"UNVERIFIED")
        observed["servers"][0].update(complete=True,containers=[ROW])
        self.assertEqual(m.compare(observed,documented),[])
    def test_repo_validation(self):
        for repo,ref in (("https://example.org/repo","main"),("a/b","--help"),("a/b","../main")):
            with self.assertRaises(ValueError):
                m.repo_ref(repo,ref)
