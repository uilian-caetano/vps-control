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
