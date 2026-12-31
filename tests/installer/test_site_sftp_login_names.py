import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_login_names import allocate

def site(slug, domain, uid):
    return SiteSpec(slug,domain),uid,uid

class LoginNames(unittest.TestCase):
    def setUp(self):
        self.a = site("caetano","caetano.cdns.dev.br",1001)
        self.b = site("uilian","uilian.cdns.dev.br",1002)
    def allocate(self, sites, extra=(), previous=None):
        return allocate(sites,{item[0].user for item in sites}|set(extra),previous)
    def test_friendly_unique(self):
        self.assertEqual(self.allocate([self.b,self.a]),{
            "caetano":("caetano.cdns.dev.br",1001,1001,"caetano"),
            "uilian":("uilian.cdns.dev.br",1002,1002,"uilian")})
    def test_system_name_and_reserved_prefix(self):
        for domain in ("root.example.org","www-data.example.org","vps-example.org","9abc.example.org"):
            a=site("alpha",domain,1001)
            self.assertEqual(self.allocate([a])["alpha"][3],a[0].user)
        self.assertEqual(self.allocate([self.a],["caetano"])["caetano"][3],self.a[0].user)
    def test_two_sites_same_name(self):
        b=site("caetano-two","caetano.other.org",1002)
        self.assertEqual({x[3] for x in self.allocate([self.a,b]).values()},{self.a[0].user,b[0].user})
        previous=self.allocate([self.a])
        result=self.allocate([self.a,b],previous=previous)
        self.assertEqual(result["caetano"],previous["caetano"])
        self.assertEqual(result[b[0].slug][3],b[0].user)
    def test_no_silent_rename(self):
        first=self.allocate([self.a])
        with self.assertRaises(ValueError): self.allocate([self.a],["caetano"],first)
        changed=site("caetano","caetano.cdns.dev.br",1999)
        with self.assertRaises(ValueError): self.allocate([changed],previous=first)
        with self.assertRaises(ValueError): self.allocate([self.b],previous=first)
    def test_ambiguous_generation(self):
        for b in (site("uilian","uilian.cdns.dev.br",1001),site("uilian","caetano.cdns.dev.br",1002),self.a):
            with self.assertRaises(ValueError): self.allocate([self.a,b])
        with self.assertRaises(ValueError): allocate([self.a],set())
    def test_long_label(self):
        a=site("alpha", "a"*33+".example.org",1001)
        self.assertEqual(self.allocate([a])["alpha"][3],a[0].user)

    def test_exact_per_user_paths_and_authentication(self):
        from site_sftp_login_names import candidate_config
        names=self.allocate([self.a,self.b])
        entries=[(self.a[0],"password"),(self.b[0],"key")]
        text=candidate_config(entries,names,port=2227)
        self.assertIn("AllowUsers caetano uilian\n",text)
        self.assertIn("Match User caetano\n    ChrootDirectory /srv/vps-control/sftp/vps-site-caetano\n    AuthorizedKeysFile /etc/vps-control-sftp/keys/vps-site-caetano\n    PasswordAuthentication yes",text)
        self.assertIn("Match User uilian\n    ChrootDirectory /srv/vps-control/sftp/vps-site-uilian\n",text)
        self.assertNotIn("/%u",text)
        self.assertIn("DisableForwarding yes",text)
        for x in ({}, {**names,"caetano":("caetano.cdns.dev.br",1001,1001,"root")}, {**names,"uilian":("uilian.cdns.dev.br",1001,1002,"uilian")}):
            with self.assertRaises(ValueError):candidate_config(entries,x)
