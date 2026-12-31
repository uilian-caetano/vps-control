import json,os,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import ExitStack
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import component_review as review

JOB='12345678-1234-1234-1234-123456789012'
BLOCKED='12345678-1234-1234-1234-123456789013'

class ComponentReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.state=Path(self.temp.name);self.state.chmod(0o700)
        (self.state/'needs-review').write_text(BLOCKED)
        (self.state/(BLOCKED+'.private')).mkdir(mode=0o700)
        self.info=SimpleNamespace(st_dev=1,st_ino=2,st_mtime_ns=3)
    def context(self):
        stack=ExitStack();self.addCleanup(stack.close)
        for name,kwargs in (
            ('boundary',{'return_value':{'active':202,'rollback':201}}),
            ('marker',{'return_value':(BLOCKED,self.info)}),
            ('file_bytes',{'return_value':(b'{"status":"review"}',self.info)}),
            ('all_done',{'return_value':[]}),
            ('installed',{'return_value':{'nginx':'1'}}),
            ('histories',{}),('SFTP_STATE',{'new':self.state}),('read_registry',{'return_value':[]}),
            ('SftpRuntime',{}),('admin_snapshot',{'return_value':'a'*64}),
            ('service_proof',{'return_value':{'ssh.service':'active'}}),
            ('hosting_budget',{'return_value':(1,[])}),('read_ips',{'return_value':{'8.8.8.8'}}),
            ('POLICY',{'new':self.state/'missing-policy'}),('PAM_POLICY',{'new':self.state/'missing-pam'}),
            ('PRIVATE',{'new':self.state/'missing-private'}),('PUBLIC',{'new':self.state/'missing-public'})):
            stack.enter_context(patch.object(review,name,**kwargs))
        return stack
    def test_only_pre_mutation_empty_history_allows_plan(self):
        self.context()
        result=review.inspect(JOB,state=self.state)
        self.assertEqual((result['blocked'],result['safe'],result['cause']),(True,True,'before-mutation'))
        self.assertEqual(len(result['approval']),64)
        (self.state/(BLOCKED+'.private')/'apt.log').write_text('synthetic')
        self.assertEqual(review.inspect(JOB,state=self.state),review.public(True,False,'job-history'))
    def test_incomplete_apt_history_remains_blocked(self):
        self.context()
        with patch.object(review,'all_done',side_effect=RuntimeError('private details')):
            self.assertEqual(review.inspect(JOB,state=self.state),review.public(True,False,'apt-review'))
    def test_review_only_window_never_relaxes_smoke(self):
        from site_sftp_qa_smoke import qa_update_window
        auto=self.state/'auto.json';flag=self.state/'auto-enabled'
        auto.write_text(json.dumps({'status':'waiting','enabled':True,'next_check':99}));auto.chmod(0o640)
        flag.write_bytes(b'qa-only\n');flag.chmod(0o640)
        qa_update_window(auto,review_only=True,now=100)
        with self.assertRaises(RuntimeError):qa_update_window(auto,now=100)
        (self.state/'auto-running').write_text('pending')
        with self.assertRaises(RuntimeError):qa_update_window(auto,review_only=True,now=100)
        (self.state/'auto-running').unlink();flag.unlink()
        with self.assertRaises(OSError):qa_update_window(auto,review_only=True,now=100)

    def test_readonly_review_does_not_create_sftp_history(self):
        self.context()
        self.assertTrue(review.inspect(JOB,state=self.state)['safe'])
        self.assertFalse((self.state/'transactions').exists())

    def test_clear_rejects_stale_plan_before_touching_marker(self):
        with patch.object(review,'qa_boundary'),patch.object(review,'state_lock',return_value=321),patch.object(review.os,'close') as close,patch.object(review,'inspect',return_value=review.public(True,False,'apt-review')):
            with self.assertRaises(RuntimeError):review.clear(JOB,'a'*64,confirm=True,snapshot=True,state=self.state)
            close.assert_called_once_with(321)
            self.assertTrue((self.state/'needs-review').exists())
            self.assertFalse((self.state/'review-history').exists())
    def test_clear_only_exact_marker_and_preserves_history(self):
        plan=review.public(True,True,'before-mutation','a'*64)
        fd=os.open('/dev/null',os.O_RDONLY)
        with patch.object(review,'qa_boundary'),patch.object(review,'state_lock',return_value=fd),patch.object(review,'inspect',return_value=plan),patch.object(review,'marker',return_value=(BLOCKED,self.info)):
            self.assertEqual(review.clear(JOB,'a'*64,confirm=True,snapshot=True,state=self.state),{'status':'review-cleared'})
        with self.assertRaises(OSError):os.fstat(fd)
        self.assertFalse((self.state/'needs-review').exists())
        record=json.loads((self.state/'review-history'/(BLOCKED+'.'+JOB+'.json')).read_text())
        self.assertEqual(record['status'],'done')
        self.assertTrue((self.state/(BLOCKED+'.private')).exists())
