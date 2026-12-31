import base64,os,struct,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_specs import SiteSpec
from site_publication_plan import PublicationTarget
from site_sftp_identity import checked_identity,requested_change,require_revoked
from site_sftp_registry import change
from site_sftp_store import commit_registry


def key(byte):return 'ssh-ed25519 '+base64.b64encode(struct.pack('>I',11)+b'ssh-ed25519'+struct.pack('>I',32)+byte*32).decode()

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.site=SiteSpec('alpha','alpha.test',local=True);self.target=PublicationTarget(1,100,self.site,('alpha.test',));self.record={'slug':'alpha','domain':'alpha.test','status':'active','uid':1001,'gid':1001};self.identity=(self.site,1001,1001)
    def test_identity_requires_matching_manifest(self):
        self.assertEqual(checked_identity(self.target,'reserved',self.record,(1001,1001)),self.identity)
        for state,record,account in [('draft',self.record,(1001,1001)),('reserved',{**self.record,'status':'retired'},(1001,1001)),('reserved',self.record,(1002,1001)),('reserved',{**self.record,'domain':'other.test'},(1001,1001))]:
            with self.assertRaises(RuntimeError):checked_identity(self.target,state,record,account)
    def test_fingerprint_and_existing_identity(self):
        registry=requested_change([],self.target,self.target.fingerprint,self.identity,key(b'a'),lambda slug:self.identity)
        self.assertEqual(registry,change([],self.site,1001,1001,key(b'a')))
        with self.assertRaises(RuntimeError):requested_change(registry,self.target,'a'*64,self.identity,key(b'b'),lambda slug:self.identity)
        with self.assertRaises(RuntimeError):requested_change(registry,self.target,self.target.fingerprint,self.identity,key(b'b'),lambda slug:(self.site,1002,1001))
        self.assertEqual(requested_change(registry,self.target,self.target.fingerprint,self.identity,None,lambda slug:self.identity),[])
    @unittest.skipUnless(os.name=='posix','POSIX registry fixture')
    def test_delete_guard_registry_and_resources(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);state=base/'state';state.mkdir(mode=0o700);keys=base/'keys';keys.mkdir();root=base/'root';root.mkdir();units=base/'units';units.mkdir()
            args={'state':state,'keys':keys,'root':root,'units':units}
            self.assertTrue(require_revoked(self.site,**args));records=change([],self.site,1001,1001,key(b'a'));commit_registry(state,[],records)
            with self.assertRaises(RuntimeError):require_revoked(self.site,**args)
            commit_registry(state,records,[]);(keys/self.site.user).write_text('unmanaged')
            with self.assertRaises(RuntimeError):require_revoked(self.site,**args)
            (keys/self.site.user).unlink();(root/self.site.user).mkdir()
            with self.assertRaises(RuntimeError):require_revoked(self.site,**args)
