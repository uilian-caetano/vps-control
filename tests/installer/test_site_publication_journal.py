import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_journal import PublicationJournal,start_record,end_record
from site_publication_plan import PublicationTarget
from site_specs import SiteSpec

A="12345678-1234-1234-1234-123456789012"
B="12345678-1234-1234-1234-123456789013"

def target(local=False):
    site=SiteSpec("sample","sample.test" if local else "sample.example.net",local=local)
    return PublicationTarget(1,10,site,(site.domain,))

class JournalTests(unittest.TestCase):
    def test_sequence_and_same_job(self):
        t=target();r=start_record(t,"reserve",A,now=10)
        for current,nxt in (("reserve","dns"),("dns","http"),("http","ssl"),("ssl","complete")):
            r=end_record(t,r,A,current,next_stage=nxt,now=11)
            if nxt!="complete":
                with self.assertRaises(RuntimeError):start_record(t,nxt,B,r,now=12)
                r=start_record(t,nxt,A,r,now=12)
        self.assertEqual(r["status"],"done")
        with self.assertRaises(RuntimeError):start_record(t,"complete",B,r)

    def test_safe_retry_and_uncertain_refusal(self):
        t=target();r=start_record(t,"http",A)
        with self.assertRaises(RuntimeError):start_record(t,"http",B,r,verified_retry=True)
        review=end_record(t,r,A,"http")
        with self.assertRaises(RuntimeError):start_record(t,"http",B,review)
        self.assertEqual(start_record(t,"http",B,review,verified_retry=True)["status"],"running")
        dns=start_record(t,"dns",A)
        with self.assertRaises(RuntimeError):start_record(t,"dns",B,end_record(t,dns,A,"dns"),verified_retry=True)
        failed=end_record(t,r,A,"http",safe_failure=True)
        with self.assertRaises(RuntimeError):start_record(t,"http",B,failed)
        again=start_record(t,"http",B,failed,verified_retry=True)
        self.assertEqual(again["attempts"],2)
        with self.assertRaises(RuntimeError):end_record(t,again,A,"http",next_stage="ssl")

    def test_identity_and_no_skipping(self):
        t=target();r=start_record(t,"dns",A)
        with self.assertRaises(RuntimeError):end_record(t,r,A,"dns",next_stage="ssl")
        with self.assertRaises(RuntimeError):end_record(target(True),r,A,"dns",next_stage="http")
        local=target(True);r=start_record(local,"reserve",A)
        self.assertEqual(end_record(local,r,A,"reserve",next_stage="complete")["status"],"done")

    @unittest.skipUnless(os.name=="posix" and os.geteuid()==0,"root Linux descartavel")
    def test_disk_checkpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"state";j=PublicationJournal(target(),p)
            self.assertIsNone(j.read());j.begin("reserve",A)
            self.assertEqual(j.path.stat().st_mode&0o777,0o600)
            self.assertEqual(j.end(A,"reserve",next_stage="dns")["status"],"pending")
            self.assertEqual(j.read()["stage"],"dns")
            j.path.chmod(0o644)
            with self.assertRaises(RuntimeError):j.read()
