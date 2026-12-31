import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_transaction import plan,digest,backup,extended_sqlite_supported
from site_specs import SiteSpec
from site_backup_manifest import site_identity
from site_hosting_transaction import TransactionError
SITE=site_identity(SiteSpec('demo','demo.test',local=True),1,100,1234,runtime='php')
STATE={'site':SITE,'release':'a'*64,'services':'b'*64,'source':'c'*64,'key_id':'d'*64,'destination':'e'*64,'admitted_bytes':4096,'dedicated_cipher_uid':2222}
PROOF={'site':SITE,'archive_id':'f'*64,'cipher_sha256':'1'*64,'manifest_sha256':'2'*64,'files':2,'bytes':1024}
class Runtime:
    def __init__(self,fail=''):self.events=[];self.rows=[];self.fail=fail;self.paused=False
    def preflight(self):return STATE
    def record(self,row,initial):self.rows.append(row['phase'])
    def quiesce(self,expected):self.events.append('quiesce');self.paused=True;return self.fail!='quiesce'
    def quiescent(self,expected):return self.paused
    def capture_encrypt(self,expected,job):self.events.append('capture');return PROOF
    def verify_candidate(self,expected,proof):return self.fail!='verify'
    def resume(self,expected):self.events.append('resume');self.paused=False;return self.fail!='resume'
    def services_restored(self,expected):return not self.paused and self.fail!='resume'
    def retire_plaintext(self,expected,job):self.events.append('retire');return self.fail!='retire'
    def commit_candidate(self,expected,proof):self.events.append('commit');return self.fail!='commit'
    def published(self,expected,proof):return True
    def discard_unpublished_exact(self,expected,job,proof):self.events.append('discard');return True
class Tests(unittest.TestCase):
    def apply(self,rt):return backup(rt,'0'*32,digest(plan(STATE)),confirmed=True)
    def test_extended_capture_requires_compatible_verified_pair(self):
        for pair in (None,{},{"fixture":"synthetic"},{"active":329,"rollback":327},
                     {"active":328,"rollback":328},{"active":329,"rollback":True},
                     {"active":"329","rollback":328},{"active":329,"rollback":328,"other":True}):
            self.assertFalse(extended_sqlite_supported(pair))
        self.assertTrue(extended_sqlite_supported({"active":329,"rollback":328}))
        self.assertTrue(extended_sqlite_supported({"active":330,"rollback":329}))
    def test_exact_order_and_resumption_before_publication(self):
        rt=Runtime();self.assertEqual(self.apply(rt),PROOF)
        self.assertEqual(rt.events,['quiesce','capture','retire','resume','commit'])
        self.assertEqual(rt.rows[-1],'done')
    def test_wrong_approval_and_key_uid(self):
        rt=Runtime()
        with self.assertRaises(TransactionError):backup(rt,'0'*32,'a'*64,confirmed=True)
        self.assertFalse(rt.events)
        with self.assertRaises(TransactionError):plan({**STATE,'dedicated_cipher_uid':SITE['uid']})
    def test_verify_failure_restores_and_discards_only_unpublished(self):
        rt=Runtime('verify')
        with self.assertRaises(RuntimeError):self.apply(rt)
        self.assertEqual(rt.events,['quiesce','capture','retire','resume','discard'])
        self.assertEqual(rt.rows[-1],'rolled_back')
    def test_uncertain_commit_never_discards(self):
        rt=Runtime('commit')
        with self.assertRaises(RuntimeError):self.apply(rt)
        self.assertNotIn('discard',rt.events);self.assertEqual(rt.rows[-1],'review')
    def test_resume_not_proven_no_publish(self):
        rt=Runtime('resume')
        with self.assertRaises(RuntimeError):self.apply(rt)
        self.assertNotIn('commit',rt.events);self.assertEqual(rt.rows[-1],'review')
        self.assertEqual(rt.events.count('resume'),1)
    def test_cleanup_failure_still_resumes_once(self):
        rt=Runtime('retire')
        with self.assertRaises(RuntimeError):self.apply(rt)
        self.assertFalse(rt.paused);self.assertEqual(rt.events,['quiesce','capture','retire','resume'])
        self.assertEqual(rt.rows[-1],'review')
if __name__=='__main__':unittest.main()
