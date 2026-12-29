import base64,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_sftp_qa_smoke import recovery_sites
from site_sftp_registry import entry
from site_specs import SiteSpec

class RecoveryTests(unittest.TestCase):
    def test_only_initial_disposable_grant(self):
        names=['sftpqa12345678','sftpqaabcdef12']
        rows=[(names[0],'sftpqa123456789abc.test',1,'reserved'),(names[1],'sftpqaabcdefabcdef.test',1,'reserved')]
        key='ssh-ed25519 '+base64.b64encode(struct.pack('>I',11)+b'ssh-ed25519'+struct.pack('>I',32)+bytes(range(32))).decode()
        record=entry(SiteSpec(names[0],rows[0][1],local=True),1001,1001,key)
        report={'status':'review','sites':names,'created':names};tx={'status':'review','old':[],'new':[record]}
        self.assertEqual(recovery_sites(report,rows,tx),(names,[record]))
        for bad in ({**tx,'old':[record]},{**tx,'status':'done'},{**tx,'new':[entry(SiteSpec(names[1],rows[1][1],local=True),1002,1002,key)]}):
            with self.assertRaises(RuntimeError):recovery_sites(report,rows,bad)
        for bad in ([(*rows[0][:2],0,'reserved'),rows[1]], [('real-site','real.example',1,'reserved'),rows[1]],rows[:1]):
            with self.assertRaises(RuntimeError):recovery_sites(report,bad,tx)
