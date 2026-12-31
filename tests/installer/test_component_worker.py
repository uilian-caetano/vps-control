import os,json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import component_worker as worker


@unittest.skipUnless(os.name=="posix","Debian file flags")
class ComponentWorkerTests(unittest.TestCase):
    def test_request_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"request"
            path.write_text("python")
            path.chmod(0o600)
            self.assertEqual(worker.read_request(path,os.geteuid()),"python")
            path.write_text("mariadb")
            self.assertEqual(worker.read_request(path,os.geteuid()),"mariadb")
            for payload in ("mysql","python\n","python;id"):
                path.write_text(payload)
                with self.assertRaises(RuntimeError):
                    worker.read_request(path,os.geteuid())
            path.unlink()
            path.symlink_to("/etc/passwd")
            with self.assertRaises(OSError):
                worker.read_request(path,os.geteuid())

    def test_plan_refuses_removal_and_upgrade(self):
        for text in ("Remv test", "Inst python3-venv [1] (2 Debian)"):
            with patch.object(worker,"run",side_effect=["",text]):
                with self.assertRaises(RuntimeError):
                    worker.plan()

    def test_prepared_runtime_no_apt(self):
        with patch.object(worker,"installed",return_value=True), patch.object(worker,"capacity") as capacity:
            worker.prepare(Path("/unused"))
            capacity.assert_not_called()

    def test_existing_mariadb_requires_original_verified_receipt(self):
        with patch.object(worker,"installed",return_value=True),patch("site_mariadb_prepared.verify_prepared",side_effect=RuntimeError("missing")) as verify,patch("site_mariadb_prepared.issue_after_fresh") as issue,patch.object(worker,"capacity") as capacity:
            with self.assertRaises(RuntimeError):worker.prepare(Path("/unused"),"mariadb")
            verify.assert_called_once();issue.assert_not_called();capacity.assert_not_called()
        with patch.object(worker,"installed",return_value=True),patch("site_mariadb_prepared.verify_prepared",return_value=True),patch("site_mariadb_prepared.issue_after_fresh") as issue:
            worker.prepare(Path("/unused"),"mariadb");issue.assert_not_called()
    def test_partial_mariadb_refuses_before_mutation(self):
        with patch.object(worker,"installed",side_effect=[True,False]),patch("site_mariadb_prepared.issue_after_fresh") as issue:
            with self.assertRaises(RuntimeError):worker.maria_preparation_state()
            issue.assert_not_called()

    def test_fresh_mariadb_receipt_only_after_apt_and_masks(self):
        planned=[("mariadb-server","1:11.8.1-1"),("php8.4-mysql","8.4.1-1")]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);units=root/"units";units.mkdir();logdir=root/"job";logdir.mkdir()
            order=[]
            def apt(*args,**kwargs):
                order.append("apt")
                self.assertTrue((root/"policy").exists())
            def issue(path,*,fresh_before,planned):
                self.assertEqual(order,["apt"]);self.assertTrue(fresh_before)
                self.assertEqual(path,root/"mariadb-prepared.json")
                self.assertEqual(planned,[("mariadb-server","1:11.8.1-1"),("php8.4-mysql","8.4.1-1")])
                for name in worker.CATALOG["mariadb"][1]:self.assertEqual(os.readlink(units/name),"/dev/null")
                order.append("receipt")
            def run(*args):
                return "masked" if "LoadState" in args else ""
            with patch.object(worker,"STATE",root),patch.object(worker,"UNITS",units),patch.object(worker,"POLICY",root/"policy"),patch.object(worker,"maria_preparation_state",return_value="fresh"),patch.object(worker,"capacity"),patch.object(worker,"check_fresh"),patch.object(worker,"plan",return_value=planned),patch.object(worker,"changes",return_value=planned),patch.object(worker,"run",side_effect=run),patch.object(worker,"installed",return_value=True),patch.object(worker.subprocess,"run",side_effect=apt),patch("site_mariadb_prepared.issue_after_fresh",side_effect=issue),patch("site_mariadb_prepared.verify_prepared",return_value=True):
                worker.prepare(logdir,"mariadb")
            self.assertEqual(order,["apt","receipt"])
            self.assertFalse((root/"policy").exists())
    def test_fresh_mariadb_failed_apt_does_not_mint_receipt(self):
        planned=[("mariadb-server","1:11.8.1-1"),("php8.4-mysql","8.4.1-1")]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);units=root/"units";units.mkdir();logdir=root/"job";logdir.mkdir()
            with patch.object(worker,"STATE",root),patch.object(worker,"UNITS",units),patch.object(worker,"POLICY",root/"policy"),patch.object(worker,"maria_preparation_state",return_value="fresh"),patch.object(worker,"capacity"),patch.object(worker,"check_fresh"),patch.object(worker,"plan",return_value=planned),patch.object(worker,"changes",return_value=planned),patch.object(worker,"run"),patch.object(worker.subprocess,"run",side_effect=worker.subprocess.CalledProcessError(1,"apt")),patch("site_mariadb_prepared.issue_after_fresh") as issue:
                with self.assertRaises(worker.subprocess.CalledProcessError):worker.prepare(logdir,"mariadb")
                issue.assert_not_called()
            self.assertFalse((root/"policy").exists())

    def test_catalog_and_existing_paths(self):
        self.assertEqual(worker.CATALOG["mariadb"][0],("mariadb-server","php8.4-mysql"))
        self.assertEqual(worker.CATALOG["python"][0],("python3-venv","gunicorn","uvicorn"))
        self.assertEqual(worker.CATALOG["python"][1],("gunicorn.service","gunicorn.socket"))
        with patch.object(worker,"installed",return_value=False), patch.object(worker.os.path,"lexists",return_value=True):
            with self.assertRaises(RuntimeError):
                worker.check_fresh("mariadb")

    def test_atomic_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"status"
            worker.publish(path,"running")
            worker.publish(path,"prepared")
            self.assertEqual(path.read_text(),'{"status": "prepared"}')
            self.assertEqual(path.stat().st_mode & 0o777,0o644)

    def test_dependency_request_has_only_fixed_parameters(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"request";path.touch(mode=0o600)
            plan={"component":"python","action":"plan"}
            apply={"component":"sftp-password","action":"apply","approval":"a"*64,"snapshot":True}
            smoke={"component":"sftp-password","action":"sftp-smoke","snapshot":True}
            python_smoke={"component":"python","action":"python-smoke","snapshot":True}
            for valid in (plan,apply,smoke,python_smoke):
                path.write_text(json.dumps(valid))
                self.assertEqual(worker.read_request(path,os.geteuid()),valid)
            for bad in (plan|{"package":"curl"},apply|{"snapshot":False},apply|{"approval":"bad"},apply|{"component":"redis"},
                        smoke|{"external":True},smoke|{"snapshot":False},python_smoke|{"entry":"arbitrary"}):
                path.write_text(json.dumps(bad))
                with self.assertRaises(RuntimeError):worker.read_request(path,os.geteuid())

    def test_read_only_plan_does_not_enter_install(self):
        job="12345678-1234-1234-1234-123456789012"
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp);path=state/(job+".component-request")
            path.write_text(json.dumps({"component":"python","action":"plan"}));path.chmod(0o600)
            plan={"component":"python","active_build":197,"rollback_build":196,"approval":"a"*64,
                  "upgrades":[],"installations":[{"name":"python3-venv","to":"3.13.5-1"}]}
            with patch.object(worker,"STATE",state),patch("site_dependency_maintenance.root_plan",return_value=plan|{"ssh":"private"}) as root_plan,patch.object(worker,"prepare") as prepare:
                worker.process(path,os.geteuid())
                root_plan.assert_called_once_with("python",job);prepare.assert_not_called()
            self.assertFalse(path.exists());self.assertFalse((state/"needs-review").exists())
            self.assertEqual(json.loads((state/(job+".json")).read_text()),{"status":"plan","plan":plan})

    def test_sftp_smoke_worker_requires_fixed_guard_and_never_replays(self):
        job="12345678-1234-1234-1234-123456789012"
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp);path=state/(job+".component-request")
            request=json.dumps({"component":"sftp-password","action":"sftp-smoke","snapshot":True})
            path.write_text(request);path.chmod(0o600)
            with patch.object(worker,"STATE",state),patch("site_sftp_password_maintenance.preflight") as preflight,patch("site_sftp_password_maintenance.verify_and_enable",return_value={"status":"done","password_ready":True}) as verify:
                worker.process(path,os.geteuid())
                preflight.assert_called_once_with(job,confirm=True,snapshot_confirmed=True)
                verify.assert_called_once_with(job,confirm=True,snapshot_confirmed=True)
                path.write_text(request);path.chmod(0o600)
                worker.process(path,os.geteuid())
                verify.assert_called_once()
            self.assertFalse(path.exists());self.assertFalse((state/"needs-review").exists())
            self.assertEqual(json.loads((state/(job+".json")).read_text()),{"status":"sftp-ready"})

    def test_python_smoke_requires_root_proof(self):
        job="12345678-1234-1234-1234-123456789012"
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp);path=state/(job+".component-request")
            path.write_text(json.dumps({"component":"python","action":"python-smoke","snapshot":True}));path.chmod(0o600)
            with patch.object(worker,"STATE",state),patch("site_python_qa_smoke.preflight") as preflight,patch("site_python_ready.verify_and_enable",return_value={"status":"done","python_ready":True}) as verify:
                worker.process(path,os.geteuid())
                preflight.assert_called_once_with(job,confirm=True,snapshot_confirmed=True)
                verify.assert_called_once_with(job,confirm=True,snapshot_confirmed=True)
            self.assertEqual(json.loads((state/(job+".json")).read_text()),{"status":"python-ready"})

    def test_summary_survives_navigation_and_never_returns_exception_text(self):
        job="12345678-1234-1234-1234-123456789012"
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp);path=state/(job+".component-request")
            path.write_text(json.dumps({"component":"sftp-password","action":"sftp-smoke","snapshot":True}));path.chmod(0o600)
            with patch.object(worker,"STATE",state),patch("site_sftp_password_maintenance.preflight",side_effect=RuntimeError("componente PAM SFTP nao preparado")):
                worker.process(path,os.geteuid())
            summary=json.loads((state/"dependency-status/sftp-password.json").read_text())
            self.assertEqual(summary["status"],"refused")
            self.assertEqual(summary["reason"],"packages")
            self.assertNotIn("componente PAM",str(summary))
            self.assertFalse((state/"needs-review").exists())

    def test_review_plan_runs_read_only_even_with_existing_blocker(self):
        job="12345678-1234-1234-1234-123456789012"
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp);path=state/(job+".component-request");block=state/"needs-review"
            block.write_text("old job");block.chmod(0o600)
            path.write_text(json.dumps({"component":"review","action":"review-plan"}));path.chmod(0o600)
            plan={"blocked":True,"safe":True,"cause":"before-mutation","approval":"a"*64}
            with patch.object(worker,"STATE",state),patch("component_review.inspect",return_value=plan) as inspect,patch("component_review.clear") as clear:
                worker.process(path,os.geteuid())
                inspect.assert_called_once_with(job);clear.assert_not_called()
            self.assertEqual(json.loads((state/(job+".json")).read_text()),{"status":"review-plan","review":plan})
            self.assertEqual(block.read_text(),"old job")

    def test_review_apply_failure_persists_fixed_reason(self):
        job="12345678-1234-1234-1234-123456789012"
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp);path=state/(job+".component-request");block=state/"needs-review"
            block.write_text("old job");block.chmod(0o600)
            path.write_text(json.dumps({"component":"review","action":"review-apply","approval":"a"*64,"snapshot":True}));path.chmod(0o600)
            with patch.object(worker,"STATE",state),patch("component_review.clear",side_effect=RuntimeError("prova de revisao mudou")):
                worker.process(path,os.geteuid())
            self.assertEqual(json.loads((state/(job+".json")).read_text()),{"status":"review-refused","reason":"stale-plan"})
            summary=json.loads((state/"dependency-status/review-apply.json").read_text())
            self.assertEqual(summary["status"],"review-refused");self.assertEqual(summary["reason"],"stale-plan")
            self.assertEqual(block.read_text(),"old job");self.assertFalse(path.exists())


if __name__=="__main__":
    unittest.main()
