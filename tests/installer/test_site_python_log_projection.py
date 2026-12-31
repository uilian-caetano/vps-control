import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_python_log_projection import render,RAW_LIMIT
class JournalTests(unittest.TestCase):
    def setUp(self):self.site=SiteSpec("alpha","alpha.example.net")
    def raw(self,**fields):
        row={"_SYSTEMD_UNIT":"vps-python-alpha.service","_UID":"1001","MESSAGE":"application error","__REALTIME_TIMESTAMP":"1798000000000000"}
        row.update(fields);return (json.dumps(row)+"\n").encode()
    def test_exact_projection(self):
        self.assertIn(b"application error",render(self.raw(),self.site,1001))
        self.assertNotIn(b"\x00",render(self.raw(MESSAGE="bad\x00"),self.site,1001))
        self.assertEqual(render(b"",self.site,1001),b"")
    def test_reject_foreign_unit_uid_unbounded(self):
        for raw in (self.raw(_SYSTEMD_UNIT="ssh.service"),self.raw(_UID="0"),self.raw(MESSAGE=["not text"]),b"x"*(RAW_LIMIT+1)):
            with self.assertRaises(RuntimeError):render(raw,self.site,1001)
