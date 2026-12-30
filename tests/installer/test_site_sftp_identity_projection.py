import sys,unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_identity_projection import project
from site_sftp_login_names import allocate

A=SiteSpec("alpha","alpha.test",local=True)
B=SiteSpec("beta","beta.test",local=True)
SITES=[(A,1001,1001),(B,1002,1002)]
P=[("root","x",0,0,"root","/root","/bin/bash"),("sshd","x",996,65534,"","/run/sshd","/usr/sbin/nologin"),
   (A.user,"x",1001,1001,"","/nonexistent","/usr/sbin/nologin"),(B.user,"x",1002,1002,"","/nonexistent","/usr/sbin/nologin"),
   ("administrator","x",1000,1000,"admin","/home/admin","/bin/bash")]
G=[("root","x",0,()),("nogroup","x",65534,()),(A.user,"x",1001,()),(B.user,"x",1002,()),("admin","x",1000,("administrator",))]
N=allocate(SITES,{x[0] for x in P})
class Tests(unittest.TestCase):
    def runp(self,*,p=P,g=G,n=N,locked={A.user,B.user}):
        return project(SITES,n,p,g,locked,day=20000)
    def test_minimal_projection(self):
        r=self.runp();self.assertEqual({line.split(":")[0] for line in r["passwd"].splitlines()},{"root","sshd","alpha","beta"})
        self.assertNotIn("administrator",str(r));self.assertNotIn("vps-site-alpha",r["passwd"])
        self.assertIn("alpha:x:1001:1001::/nonexistent:/usr/sbin/nologin",r["passwd"])
        self.assertTrue(all(line.split(":")[1]=="!" for line in r["shadow"].splitlines()))
    def test_refuses_duplicate_uid_and_groups(self):
        with self.assertRaises(ValueError):self.runp(p=P+[("collision","x",1001,1003,"","/home/conflict","/bin/bash")])
        with self.assertRaises(ValueError):self.runp(g=G[:-1]+[("admin","x",1000,(A.user,))])
        with self.assertRaises(ValueError):self.runp(g=G+[("duplicate","x",1001,())])
    def test_refuses_wrong_shell_home_or_lock(self):
        for index,field in [(5,"/home/a"),(6,"/bin/bash")]:
            p=deepcopy(P);row=list(p[2]);row[index]=field;p[2]=tuple(row)
            with self.assertRaises(ValueError):self.runp(p=p)
        with self.assertRaises(ValueError):self.runp(locked={B.user})
    def test_refuses_name_collision(self):
        with self.assertRaises(ValueError):self.runp(p=P+[("alpha","x",1003,1003,"","/home/alpha","/bin/bash")])

    def test_account_status_only_no_hash(self):
        from site_sftp_identity_projection import account_current
        status=A.user+" L 2026-12-30 0 99999 7 -1"
        valid="Last password change : Dec 30, 2026\nPassword expires : never\nPassword inactive : never\nAccount expires : never\nMinimum number of days between password change : 0\nMaximum number of days between password change : 99999\nNumber of days of warning before password expires : 7"
        self.assertTrue(account_current(A.user,status,valid))
        for aging in (valid.replace("Account expires : never","Account expires : Jan 01, 2027"),valid+"\nAccount expires : never",valid.replace("Password expires : never\n","")):
            with self.assertRaises(ValueError):account_current(A.user,status,aging)
        with self.assertRaises(ValueError):account_current(A.user,status.replace(" L "," P "),valid)
