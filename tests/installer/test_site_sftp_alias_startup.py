import sys,unittest,copy,base64,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_alias_startup import *
from site_sftp_mixed_inventory import entry

A=SiteSpec("alpha","alpha.test",local=True)
B=SiteSpec("beta","beta.test",local=True)
HASH="$2y$12$"+"a"*53
KEY="ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+b"z"*32).decode()
OLD=[entry(A,1001,1001,"password",HASH)]
NEW=OLD+[entry(B,1002,1002,"key",KEY)]
HOST={A.user,B.user,"root","sshd"}
H={A.user:HASH}
O=manifest(projection(OLD,H));N=manifest(projection(NEW,H,alias=True))
RELEASE="a"*64
JOB_ID="11111111-2222-3333-4444-555555555555"
OWNER=execution("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",1234,123456)
G0=generation(OLD,canonical_names(OLD))
G1=generation(NEW,transition_names(OLD,NEW,G0["names"],HOST))
LIFE={"status":"preparing","old":OLD,"new":NEW}
FORWARD={"status":"staged","old":O,"new":N}
REVERSE={"status":"staged","old":N,"new":O}
ERROR=(RuntimeError,ValueError)

class Startup(unittest.TestCase):
    def pick(self,**kw):
        opts=dict(committed=G0,registry=OLD,release=RELEASE,actual_manifest=N,hashes=H,pending=intent(G0,G1,JOB_ID,OWNER,"forward",RELEASE,O,N),owner=OWNER,lifecycle=LIFE,stage=FORWARD,job=JOB_ID)
        opts.update(kw)
        return select_startup(**opts)
    def test_stable_boot_requires_committed_match(self):
        self.assertEqual(select_startup(G0,OLD,RELEASE,O,H),G0)
        # Committed generations survive code updates, while only pending
        # transitions are bound to the initiating release.
        self.assertEqual(select_startup(G0,OLD,"b"*64,O,H),G0)
        with self.assertRaises(ERROR):select_startup(G0,NEW,RELEASE,N,H)
        with self.assertRaises(ERROR):select_startup(G0,OLD,RELEASE,N,H)
    def test_forward_and_reverse_exact(self):
        self.assertEqual(self.pick(),G1)
        self.assertEqual(self.pick(committed=G1,registry=NEW),G1)
        p=intent(G0,G1,JOB_ID,OWNER,"rollback",RELEASE,O,N)
        self.assertEqual(self.pick(pending=p,committed=G1,registry=NEW,actual_manifest=O,stage=REVERSE),G0)
        with self.assertRaises(ERROR):self.pick(pending=p,actual_manifest=O,stage=FORWARD)
    def test_boot_pid_and_release_bound_transaction(self):
        for owner in (None,{**OWNER,"boot":"aaaaaaaa-bbbb-cccc-dddd-ffffffffffff"},{**OWNER,"pid":1235},{**OWNER,"start":123457}):
            with self.assertRaises(ERROR):self.pick(owner=owner)
        with self.assertRaises(ERROR):self.pick(release="b"*64)
        with self.assertRaises(ERROR):self.pick(job="00000000-2222-3333-4444-555555555555")
    def test_partial_state_rejected_even_if_target_exact(self):
        for status in ("review","rolled_back","done"):
            with self.assertRaises(ERROR):self.pick(lifecycle={**LIFE,"status":status})
        for status in ("preparing","review","rolled_back"):
            with self.assertRaises(ERROR):self.pick(stage={**FORWARD,"status":status})
        wrong=copy.deepcopy(FORWARD);wrong["old"]["sshd_config"]["sha256"]="0"*64
        with self.assertRaises(ERROR):self.pick(stage=wrong)
        with self.assertRaises(ERROR):self.pick(hashes={A.user:"$2y$12$"+"b"*53})
    def test_new_short_login_does_not_rename_existing(self):
        n=read_names(G1["names"],NEW)
        self.assertEqual(n[A.slug][3],A.user)
        self.assertEqual(n[B.slug][3],"beta")
        change=transition_names(NEW,NEW,G1["names"],HOST,select_short=A.slug)
        self.assertEqual(read_names(change,NEW)[A.slug][3],"alpha")
        self.assertEqual(read_names(change,NEW)[B.slug],n[B.slug])
        removed=transition_names(NEW,[NEW[1]],G1["names"],HOST)
        self.assertEqual(set(read_names(removed,[NEW[1]])),{B.slug})
    def test_foreign_login_and_generation_refused(self):
        with self.assertRaises(ValueError):transition_names(NEW,NEW,G1["names"],HOST|{"beta"})
        bad=[entry(A,1003,1003,"password",HASH),NEW[1]]
        with self.assertRaises(ERROR):transition_names(NEW,bad,G1["names"],HOST)
        with self.assertRaises(ERROR):transition_names(NEW,NEW,G1["names"],HOST,select_short="foreign")
    def test_intent_never_contains_password_hash(self):
        p=intent(G0,G1,JOB_ID,OWNER,"forward",RELEASE,O,N)
        self.assertNotIn(HASH,str(p))
        wrong=copy.deepcopy(N);wrong["arbitrary"]={"sha256":"0"*64,"mode":0o600}
        with self.assertRaises(ERROR):intent(G0,G1,JOB_ID,OWNER,"forward",RELEASE,O,wrong)
    def test_source_verified_only_for_exact_rollback(self):
        p=intent(G0,G1,JOB_ID,OWNER,"rollback",RELEASE,O,N)
        source={"status":"source_verified","old":O,"new":O}
        self.assertEqual(self.pick(pending=p,actual_manifest=O,stage=source,forward="unstarted"),G0)
        self.assertEqual(self.pick(pending=p,actual_manifest=O,stage=source,forward={**FORWARD,"status":"rolled_back"}),G0)
        for forward in (None,FORWARD,{**FORWARD,"status":"preparing"}):
            with self.assertRaises(ERROR):self.pick(pending=p,actual_manifest=O,stage=source,forward=forward)
        with self.assertRaises(ERROR):self.pick(actual_manifest=O,stage=source,forward="unstarted")
