import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_removal_public import expected_dns,resources,deactivate
from site_publication_plan import PublicationTarget
from site_specs import SiteSpec
from site_hosting_plan import plan
from site_hosting_transaction import digest

class PublicRemovalTests(unittest.TestCase):
    def target(self):
        site=SiteSpec("demo","site.example.net");return PublicationTarget(1,100,site,(site.domain,))

    def test_canonical_dns_not_live(self):
        target=self.target();answer=expected_dns(target,{"8.8.8.8"})
        self.assertEqual(answer[target.site.domain]["A"]["addresses"],["8.8.8.8"])
        with self.assertRaises(RuntimeError):expected_dns(target,{"127.0.0.1"})

    @unittest.skipUnless(os.name=="posix","Debian filesystem")
    def test_deactivation_and_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);state=base/"state";state.mkdir(mode=0o700);target=self.target();site=target.site;ips={"8.8.8.8"}
            c=plan(site,list(target.names),ips,expected_dns(target,ips),set())
            for key,body in c["files"].items():
                file=base/key;file.parent.mkdir(parents=True,exist_ok=True);file.write_text(body);file.chmod(0o644)
            conf=base/"etc/nginx/sites-available/vps-site-demo.conf";link=base/"etc/nginx/sites-enabled/vps-site-demo.conf"
            link.parent.mkdir(parents=True);link.symlink_to(conf)
            j=state/"demo.json";j.write_text(json.dumps({"slug":"demo","domains":[site.domain],"status":"active","enabled":str(link.relative_to(base)),"files":{k:digest(v.encode()) for k,v in c["files"].items()}}));j.chmod(0o600)
            r=resources(target,ips,set(),base=base,state=state)
            syntax=Mock(side_effect=[RuntimeError("syntax"),None]);reload=Mock()
            with self.assertRaises(RuntimeError):deactivate(r,base/"failed",syntax=syntax,reload_services=reload,require_idle=Mock())
            self.assertTrue(conf.exists());self.assertTrue(link.is_symlink());reload.assert_not_called()
            self.assertEqual(json.loads((base/"failed/deactivation.json").read_text())["status"],"rolled_back")
            self.assertEqual(deactivate(r,base/"success",syntax=Mock(),reload_services=reload,require_idle=Mock()),"disabled")
            self.assertFalse(conf.exists());self.assertFalse(link.is_symlink())
            self.assertEqual((base/"success/nginx.conf").read_bytes(),r["files"][conf])

            self.assertEqual(resources(target,ips,set(),base=base,state=state,disabled_backup=base/"success"),r)
            (base/"success/nginx.conf").write_text("tampered")
            with self.assertRaises(RuntimeError):resources(target,ips,set(),base=base,state=state,disabled_backup=base/"success")
