import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_redis_ready import validate_report,FLAGS

class RedisReadyTests(unittest.TestCase):
    def fixture(self):
        return {'version':1,'status':'done','build':'000214','flags':dict.fromkeys(FLAGS,True),
                'fixtures':[{'slug':'rdqa'+'a'*8,'domain':'rdqa'+'a'*12+'.test'},
                            {'slug':'rdqa'+'b'*8,'domain':'rdqa'+'b'*12+'.test'}]}
    def test_complete_two_distinct_uids(self):
        self.assertEqual(validate_report(self.fixture())['status'],'done')
    def test_missing_proof_and_duplicate_refused(self):
        value=self.fixture();value['flags']['cross_uid_denied']=False
        with self.assertRaises(RuntimeError):validate_report(value)
        value=self.fixture();value['fixtures'][1]=value['fixtures'][0]
        with self.assertRaises(RuntimeError):validate_report(value)
        value=self.fixture();value['build']='000213'
        with self.assertRaises(RuntimeError):validate_report(value)
    def test_unknown_or_partial_not_approved(self):
        value=self.fixture();value['status']='review'
        with self.assertRaises(RuntimeError):validate_report(value)
        value=self.fixture();value['fixtures'][1]['slug']='real-site'
        with self.assertRaises(RuntimeError):validate_report(value)

if __name__=='__main__':unittest.main()
