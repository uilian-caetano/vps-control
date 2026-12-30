import io,os,sys,tarfile,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))

@unittest.skipUnless(os.name=="posix" and os.geteuid()==0,"root fixture")
class StageTests(unittest.TestCase):
    def test_stage_requires_increasing_build(self):
        from github_qa_deploy import stage_package
        from github_qa_policy import digest
        sha="a"*40;data=io.BytesIO()
        with tarfile.open(fileobj=data,mode="w:gz") as tar:
            for name,content in [("BUILD",b"000158\n"),("REVISION",sha.encode())]:
                info=tarfile.TarInfo(name);info.size=len(content);tar.addfile(info,io.BytesIO(content))
        payload=data.getvalue();approved={"sha":sha};archive={"build":"000158","tar":payload,"tar_sha256":digest(payload)}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            with self.assertRaises(RuntimeError):stage_package(approved,archive,path,"000158")
            out=stage_package(approved,archive,path,"000157");self.assertEqual((out/"BUILD").read_text().strip(),"000158")


class PreparedTests(unittest.TestCase):
    def test_exact_prepared_schema_and_hash(self):
        from github_qa_deploy import checked_prepared
        from github_qa_policy import digest
        sha="a"*40;approved={"sha":sha,"id":3,"run":4,"size":8,"digest":"b"*64}
        archive={"build":"000242","tar":b"fixture","tar_sha256":digest(b"fixture")}
        self.assertEqual(checked_prepared(sha,(approved,archive)),(approved,archive))
        for p in (({**approved,"sha":"c"*40},archive),(approved,{**archive,"tar":b"changed"}),(approved,{**archive,"url":"external"})):
            with self.assertRaises(RuntimeError):checked_prepared(sha,p)
