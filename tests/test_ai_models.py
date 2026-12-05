# SPDX-License-Identifier: GPL-3.0-only
import json
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from termuxlop import ai_models as ai

P=dict(name="test",host="example.org",user="test",port=22,key="")
class AIModelTests(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            (p/"model.gguf").write_bytes(b"GGUF1234")
            (p/"broken.gguf").write_bytes(b"no")
            (p/"alias.gguf").symlink_to(p/"model.gguf")
            rows,partial=ai.scan_gguf(p)
            self.assertFalse(partial)
            self.assertEqual({r[0]:r[3] for r in rows},{"model.gguf":"GGUF","broken.gguf":"INVALID HEADER"})
            self.assertTrue(ai.scan_gguf(p,budget=1)[1])
    def test_endpoint_rules(self):
        p=ai.endpoint(dict(name="test",kind="openai",url="http://10.77.0.3:8080/v1"))
        self.assertEqual(p["url"],"http://10.77.0.3:8080")
        for url in ("http://example.org","https://user:pass@example.org","https://example.org/?token=x","file:///etc/passwd","https://example.org/../x","https://example.org/#x"):
            with self.subTest(url=url),self.assertRaises(ValueError):
                ai.endpoint(dict(name="test",kind="openai",url=url))
    def test_private_profiles(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"ai.json"
            rows=[dict(name="test",kind="ollama",url="http://127.0.0.1:11434")]
            ai.write_endpoints(rows,p)
            self.assertEqual(ai.read_endpoints(p),rows)
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
    def test_models(self):
        payload=json.dumps({"models":[{"name":"granite","size":10,"details":{"quantization_level":"Q4"}}]}).encode()
        self.assertEqual(ai.parse_models(payload,"ollama"),[("granite",10,"Q4")])
        self.assertEqual(ai.parse_models(b'{"data":[{"id":"model"}]}',"openai"),[("model",None,None)])
        self.assertEqual(ai.parse_models(b'{"models":[]}',"ollama"),[])
        with self.assertRaises(ValueError):
            ai.parse_models(b'{"error":"unavailable"}',"ollama")
    def test_ssh_fixed_command(self):
        args=ai.ssh_args(P,"ollama",11434)
        self.assertIn("BatchMode=yes",args)
        self.assertIn("StrictHostKeyChecking=yes",args)
        self.assertIn("ForwardAgent=no",args)
        remote=shlex.split(args[-1])
        self.assertEqual(remote[-1],"http://127.0.0.1:11434/api/tags")
        self.assertNotIn("--location",remote)
        with self.assertRaises(ValueError):
            ai.ssh_args(P,"ollama","11434;id")
    def test_bounded_request(self):
        status,rows=ai.request([sys.executable,"-c","print(\'{\"data\":[{\"id\":\"test\"}]}\')"],"openai")
        self.assertEqual((status,rows),("OK",[("test",None,None)]))
        status,_=ai.request([sys.executable,"-c","print('x'*1100000)"],"openai")
        self.assertEqual(status,"INVALID RESPONSE")
