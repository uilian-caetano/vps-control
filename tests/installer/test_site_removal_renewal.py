import sys,os,json,tempfile
from unittest.mock import patch
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_removal_renewal import renewal_matches
import site_removal_renewal as renewal

class RenewalPolicyTests(unittest.TestCase):
    def setUp(self):
        name="vps-control-alpha";live="/etc/letsencrypt/live/"+name;root="/var/lib/vps-control-acme/challenges/alpha"
        self.c={"slug":"alpha","domains":["alpha.example.net"],"lineage":live,"webroot":root}
        self.config={"version":"4.0","archive_dir":"/etc/letsencrypt/archive/"+name,**{key:live+"/"+key+".pem" for key in ("cert","chain","fullchain","privkey")},"renewalparams":{"authenticator":"webroot","webroot_path":[root],"webroot_map":{"alpha.example.net":root}}}
    def test_exact_managed_lineage(self):
        self.assertTrue(renewal_matches(self.c,self.config))
    def test_refuse_foreign_lineage_and_hooks(self):
        self.config["renewalparams"]["deploy_hook"]="unexpected"
        with self.assertRaises(RuntimeError):renewal_matches(self.c,self.config)
        del self.config["renewalparams"]["deploy_hook"]
        self.config["privkey"]="/etc/letsencrypt/live/other/privkey.pem"
        with self.assertRaises(RuntimeError):renewal_matches(self.c,self.config)
    def test_refuse_additional_names(self):
        self.config["renewalparams"]["webroot_map"]["other.example.net"]=self.c["webroot"]
        with self.assertRaises(RuntimeError):renewal_matches(self.c,self.config)


    def test_source_mode_accepts_only_canonical_certbot_metadata(self):
        from types import SimpleNamespace
        import stat
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"fixture.conf";p.write_bytes(b"x")
            for mode,source,allowed in [(0o600,False,True),(0o644,True,True),
                                         (0o644,False,False),(0o666,True,False),
                                         (0o640,True,False),(0o755,True,False)]:
                with self.subTest(mode=oct(mode),source=source),patch.object(renewal.os,"fstat",return_value=SimpleNamespace(
                        st_mode=stat.S_IFREG|mode,st_uid=0,st_nlink=1,st_size=1)):
                    if allowed:self.assertEqual(renewal.read_renewal(p,source=source)[0],b"x")
                    else:
                        with self.assertRaises(RuntimeError):renewal.read_renewal(p,source=source)
            with patch.object(renewal.os,"fstat",return_value=SimpleNamespace(
                    st_mode=stat.S_IFREG|0o644,st_uid=1000,st_nlink=1,st_size=1)):
                with self.assertRaises(RuntimeError):renewal.read_renewal(p,source=True)

    def test_backup_persisted_before_source_unlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'renewal';source.mkdir(mode=0o700);backup=root/'history';backup.mkdir(mode=0o700)
            path=source/'vps-control-alpha.conf';data=b'fixture renewal only';path.write_bytes(data);path.chmod(0o600);info=path.stat()
            def read(p,*,source=False):return p.read_bytes(),p.stat()
            with patch.object(renewal,'verify_renewal',return_value=(path,data,info)),patch.object(renewal,'read_renewal',side_effect=read):
                self.assertEqual(renewal.disable_renewal(self.c,backup,renewal_dir=source),'disabled')
            self.assertFalse(path.exists());self.assertEqual((backup/'renewal.conf').read_bytes(),data)
            self.assertEqual((backup/'renewal.conf').stat().st_mode&0o777,0o600)
            self.assertEqual(json.loads((backup/'renewal.json').read_text())['status'],'disabled')

    def test_unlink_failure_keeps_source_and_exact_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'renewal';source.mkdir(mode=0o700);backup=root/'history';backup.mkdir(mode=0o700)
            path=source/'vps-control-alpha.conf';data=b'fixture renewal only';path.write_bytes(data);path.chmod(0o600);info=path.stat()
            real_unlink=Path.unlink
            def deny(target,*args,**kwargs):
                if target==path:raise OSError('injected failure')
                return real_unlink(target,*args,**kwargs)
            def read(p,*,source=False):return p.read_bytes(),p.stat()
            with patch.object(renewal,'verify_renewal',return_value=(path,data,info)),patch.object(renewal,'read_renewal',side_effect=read),patch.object(Path,'unlink',deny):
                with self.assertRaises(OSError):renewal.disable_renewal(self.c,backup,renewal_dir=source)
            self.assertEqual(path.read_bytes(),data);self.assertEqual((backup/'renewal.conf').read_bytes(),data)
            self.assertEqual(json.loads((backup/'renewal.json').read_text())['status'],'review')

    def test_legacy_failed_rename_requires_untouched_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'renewal';source.mkdir(mode=0o700);backup=root/'history';backup.mkdir(mode=0o700)
            path=source/'vps-control-alpha.conf';data=b'fixture';path.write_bytes(data);path.chmod(0o600);info=path.stat()
            marker=backup/'renewal.json';marker.write_text(json.dumps({'slug':'alpha','status':'review','sha256':renewal.digest(data),'inode':info.st_ino}));marker.chmod(0o600)
            with patch.object(renewal,'verify_renewal',return_value=(path,data,info)):
                self.assertEqual(renewal.failed_rename_boundary(self.c,backup,renewal_dir=source),(marker,backup/'renewal.failed.json'))
                (backup/'renewal.conf').write_bytes(data)
                with self.assertRaises(RuntimeError):renewal.failed_rename_boundary(self.c,backup,renewal_dir=source)

    def test_modern_copy_retry_requires_exact_source_and_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'renewal';source.mkdir(mode=0o700);backup=root/'history';backup.mkdir(mode=0o700)
            path=source/'vps-control-alpha.conf';data=b'fixture only';path.write_bytes(data);path.chmod(0o600);info=path.stat()
            marker=backup/'renewal.json';saved=backup/'renewal.conf'
            with patch.object(renewal,'verify_renewal',return_value=(path,data,info)),patch.object(renewal,'read_renewal',side_effect=lambda p,source=False:(p.read_bytes(),p.stat())):
                self.assertEqual(renewal.verified_renewal_retry_boundary(self.c,backup,renewal_dir=source),(None,None,None))
                marker.write_text(json.dumps({'slug':'alpha','status':'review','sha256':renewal.digest(data),'inode':info.st_ino}));marker.chmod(0o600)
                saved.write_bytes(data);saved.chmod(0o600)
                self.assertEqual(renewal.verified_renewal_retry_boundary(self.c,backup,renewal_dir=source),
                                 (marker,backup/'renewal.failed.json',(saved,backup/'renewal.failed.conf')))
                saved.write_bytes(b'wrong')
                with self.assertRaises(RuntimeError):renewal.verified_renewal_retry_boundary(self.c,backup,renewal_dir=source)
