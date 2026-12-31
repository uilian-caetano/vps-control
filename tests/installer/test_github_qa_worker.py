import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))

@unittest.skipUnless(os.name=="posix" and os.geteuid()==0,"root worker fixture")
class QaWorkerTests(unittest.TestCase):
    def test_contract_and_interruption(self):
        import github_qa_worker as worker
        import server
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193";p={"action":"deploy","sha":"a"*40}
        self.assertTrue(server.validate_qa({"action":"check"}));self.assertFalse(server.validate_qa({"action":"check","sha":"a"*40}));self.assertTrue(server.validate_qa(p));self.assertFalse(server.validate_qa({**p,"url":"https://external"}));self.assertFalse(server.validate_qa({"action":"configure","ciphertext":"raw-secret"}))
        self.assertTrue(server.validate_qa({"action":"auto-enable"}));self.assertTrue(server.validate_qa({"action":"auto-disable"}));self.assertFalse(server.validate_qa({"action":"auto-enable","sha":"a"*40}))
        self.assertTrue(server.validate_qa({"action":"auto-schedule","mode":"daily","time":"23:30"}))
        self.assertTrue(server.validate_qa({"action":"auto-schedule","mode":"interval","time":None}))
        self.assertFalse(server.validate_qa({"action":"auto-schedule","mode":"daily","time":"* * * * *"}))
        self.assertFalse(server.validate_qa({"action":"auto-schedule","mode":"interval","time":"23:30"}))
        self.assertFalse(server.validate_qa({"action":"auto-schedule","mode":"daily","time":"23:30","url":"https://external"}))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);root.chmod(0o750);history=root/"history";history.mkdir(mode=0o700)
            queue=root/"queue";queue.mkdir(mode=0o700);request=queue/(job+".qa-request");result=root/(job+".json")
            request.write_text(json.dumps(p));request.chmod(0o600)
            with patch.object(worker,"STATE",root),patch.object(worker,"deploy",return_value={"sha":"a"*40,"build":"000159"}) as execute:
                worker.process(request,os.getuid());self.assertFalse(request.exists());self.assertEqual(json.loads(result.read_text())["status"],"done")
                request.write_text(json.dumps(p));request.chmod(0o600);result.write_text(json.dumps({"status":"running"}));worker.process(request,os.getuid());execute.assert_called_once()
                self.assertEqual(json.loads(result.read_text()),{"status":"review"})
    def test_queue_exclusion(self):
        import server
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);root.chmod(0o750);queue=root/"queue";queue.mkdir(mode=0o700)
            with patch.multiple(server,QA_RESULTS=root,COMPONENT_QUEUE=queue):
                unrelated=queue/(job+".hosting-request");unrelated.write_text("{}")
                with self.assertRaises(OSError):server.queue_qa(job,{"action":"deploy","sha":"a"*40})
                unrelated.unlink();self.assertEqual(server.queue_qa(job,{"action":"deploy","sha":"a"*40})["status"],"queued")
                with self.assertRaises(OSError):server.queue_site_job("4a1be4bf-8a33-4511-82fa-e9b6ce567194",{},root,"hosting",1)
