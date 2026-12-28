import base64
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import site_data_worker as worker


class SiteDataWorkerTests(unittest.TestCase):
    def test_fixed_cli(self):
        p={"kind":"files","action":"replace","slug":"sample","path":"index.php","content":"aGk=","sha256":"a"*64}
        args,data=worker.command(p)
        self.assertEqual(data,b"hi")
        self.assertTrue(args[3].endswith("/site_files.py"))
        self.assertIn("--confirm",args)
        for bad in (p|{"path":"../secret"},p|{"action":"shell"},p|{"sha256":"bad"},p|{"content":"!"}):
            with self.assertRaises(ValueError):
                worker.command(bad)

    def test_results(self):
        p={"kind":"files","action":"list","slug":"sample","path":"","offset":2}
        result=worker.format_result(p,json.dumps(list(range(20))).encode())
        self.assertEqual(json.loads(base64.b64decode(result["output"])),list(range(2,14)))
        self.assertEqual(result["next"],14)
        result=worker.format_result(p|{"action":"download"},b"file")
        self.assertEqual(result["format"],"file")
        self.assertEqual(worker.format_result(p|{"action":"download"},b"x"*2049)["status"],"too_large")
