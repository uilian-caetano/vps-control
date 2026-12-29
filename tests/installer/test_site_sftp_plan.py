import base64,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_plan import public_key,site_plan,daemon_config,mount_unit
from site_specs import SiteSpec

def key():return "ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+b"x"*32).decode()+" demo"

class SftpPlanTests(unittest.TestCase):
    def setUp(self):self.a=SiteSpec("alpha","alpha.example.net");self.b=SiteSpec("bravo","bravo.example.net")
    def test_canonical_key(self):
        self.assertEqual(public_key(key()),key().removesuffix(" demo")+"\n")
        for value in ('command="oops" '+key(),key()+"\nssh-ed25519 AAAA", "ssh-rsa AAAA", "ssh-ed25519 AAAA"):
            with self.assertRaises(ValueError):public_key(value)
    def test_distinct_chroot_and_public_only(self):
        a=site_plan(self.a,key());b=site_plan(self.b,key())
        self.assertEqual(a["source"],self.a.root);self.assertNotEqual(a["chroot"],b["chroot"]);self.assertNotIn("data",a["source"])
    def test_mount_units_are_exact_and_distinct(self):
        name,unit=mount_unit(self.a)
        self.assertEqual(name,r"srv-vps\x2dcontrol-sftp-vps\x2dsite\x2dalpha-public.mount")
        self.assertIn("What="+self.a.root,unit);self.assertIn("Where=/srv/vps-control/sftp/"+self.a.user+"/public",unit)
        self.assertIn("Options=bind,rw,nodev,nosuid,noexec",unit)
        self.assertNotEqual(name,mount_unit(self.b)[0])

    def test_isolated_daemon_no_shell_or_public_bind(self):
        cfg=daemon_config([self.a,self.b]);self.assertIn("AllowUsers vps-site-alpha vps-site-bravo",cfg)
        for item in ("PasswordAuthentication no","PermitRootLogin no","DisableForwarding yes","PermitTTY no","ForceCommand internal-sftp","ChrootDirectory /srv/vps-control/sftp/%u"):
            self.assertIn(item,cfg)
        with self.assertRaises(ValueError):daemon_config([self.a],listen="0.0.0.0")
        with self.assertRaises(ValueError):daemon_config([self.a],port=22)
