import hashlib,io,sys,tarfile,zipfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from github_qa_policy import *

class ReleasePolicyTests(unittest.TestCase):
    def setUp(self):self.sha="a"*40
    def runs(self,event):
        keys=WORKFLOWS if event=="pull_request" else {BASE:WORKFLOWS[BASE]}
        rs=[{"id":k,"workflow_id":k,"head_sha":self.sha,"head_branch":BRANCH,"event":event,"repository":{"id":REPOSITORY_ID},"head_repository":{"id":REPOSITORY_ID},"path":path,"status":"completed","conclusion":"success"} for k,path in keys.items()]
        return {"workflow_runs":rs,"total_count":len(rs)}
    def test_exact_ci(self):
        self.assertEqual(release_run(self.sha,self.runs("pull_request"),self.runs("push")),BASE)
        pr=self.runs("pull_request");pr["workflow_runs"][0]["conclusion"]="failure"
        with self.assertRaises(ValueError):release_run(self.sha,pr,self.runs("push"))
        pr=self.runs("pull_request");pr["workflow_runs"][0]["head_repository"]["id"]=2
        with self.assertRaises(ValueError):release_run(self.sha,pr,self.runs("push"))
    def payload(self,revision=None,traversal=False):
        t=io.BytesIO()
        with tarfile.open(fileobj=t,mode="w:gz") as tar:
            info=tarfile.TarInfo(".");info.type=tarfile.DIRTYPE;tar.addfile(info)
            for name,content in [('REVISION',(revision or self.sha).encode()),('BUILD',b'000154'),('../foreign' if traversal else 'src/test.php',b'content')]:
                info=tarfile.TarInfo(name);info.size=len(content);tar.addfile(info,io.BytesIO(content))
        data=t.getvalue();z=io.BytesIO();name="vps-control-000154.tar.gz"
        with zipfile.ZipFile(z,'w') as archive:
            archive.writestr(name,data);archive.writestr(name+'.sha256',digest(data)+"  "+name+"\n")
        return z.getvalue()
    def approved(self,data):
        return artifact({"total_count":1,"artifacts":[{"id":5,"name":"vps-control-qa-"+self.sha,"expired":False,"size_in_bytes":len(data),"digest":"sha256:"+digest(data),"workflow_run":{"id":BASE,"repository_id":REPOSITORY_ID,"head_repository_id":REPOSITORY_ID,"head_sha":self.sha,"head_branch":BRANCH}}]},self.sha,BASE)
    def test_archive_exact(self):
        data=self.payload();self.assertEqual(verified_archive(data,self.approved(data))["build"],"000154")
        with self.assertRaises(ValueError):verified_archive(data+b'X',self.approved(data))
    def test_wrong_revision_and_traversal(self):
        for data in (self.payload(revision="b"*40),self.payload(traversal=True)):
            with self.assertRaises(ValueError):verified_archive(data,self.approved(data))
