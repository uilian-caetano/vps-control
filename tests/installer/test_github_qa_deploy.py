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


class CandidateImportTests(unittest.TestCase):
    def test_cached_active_module_never_used_and_restored(self):
        from github_qa_deploy import candidate_modules,CANDIDATE_MODULES
        from types import ModuleType
        active=ModuleType("panel_release");active.marker="active"
        prior=sys.modules.get("panel_release");before=list(sys.path)
        sys.modules["panel_release"]=active
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);base=root/"installer/debian";base.mkdir(parents=True)
                for name in CANDIDATE_MODULES:
                    body="marker='candidate'\n"
                    if name=="install_panel_dev":body+="from pathlib import Path\nSOURCE=Path(__file__).resolve().parents[2]\n"
                    if name=="manage_agent":body+="from pathlib import Path\nfrom prepare_agent import marker as prep_marker\nREPO=Path(__file__).resolve().parents[2]\n"
                    (base/(name+".py")).write_text(body)
                with candidate_modules(root) as (release,panel,manager):
                    self.assertEqual(release.marker,"candidate")
                    self.assertIsNot(release,active)
                    self.assertEqual(manager.prep_marker,"candidate")
                self.assertIs(sys.modules["panel_release"],active)
                self.assertEqual(sys.path,before)
                (base/"prepare_agent.py").write_text("raise ValueError('fixture refusal')\n")
                with self.assertRaises(ValueError):
                    with candidate_modules(root):pass
                self.assertIs(sys.modules["panel_release"],active)
                self.assertEqual(sys.path,before)
        finally:
            if prior is None:sys.modules.pop("panel_release",None)
            else:sys.modules["panel_release"]=prior
