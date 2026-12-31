"""Synthetic actual backup/restore pipeline in the proven private cgroup.
No live site, provider, service mutation, or production worker installed.
"""
import hashlib,json,os,pwd,stat,sys,time,uuid
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,"/opt/vps-control-panel/installer/debian")
import site_backup_maintenance as maintenance
from site_backup_cgroup import prove,stage_identity,plan_policy
from site_backup_keyring import Keyring,cipher_account
from site_backup_transaction import backup,plan,digest
from site_backup_restore_pipeline import staged_restore
from site_backup_stream_worker import ROOT
from site_backup_quiescence import require_only_uid_process
from site_backup_child import spawn,terminate,PYTHON
from site_backup_pipeline import poll_child
from site_specs import SiteSpec
from site_hosting_transaction import require

def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable systemd required")
    status=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(os.getresuid()==os.getresgid()==(0,0,0) and status["NoNewPrivs"].strip()=="1"
            and all(int(status[k],16)==0xe3 for k in ("CapEff","CapPrm","CapBnd"))
            and all(int(status[k],16)==0 for k in ("CapAmb","CapInh")),"fixture coordinator caps diverged")
    prove();mount=stage_identity()
    spec=SiteSpec("backupfixture","backupfixture.test",local=True)
    site=pwd.getpwnam(spec.user);site_ids=(site.pw_uid,site.pw_gid)
    ident={"slug":spec.slug,"domain":spec.domain,"site_id":1,"created_at":1,"uid":site.pw_uid,"runtime":"php"}
    root=Path("/var/lib/cdns-backup-fixture");store=root/"store";history=store/"jobs";archives=store/"archives"
    ring=Keyring(root/"keys",0);keyid=ring.create(ident,confirmed=True)
    cipher_uid,_=cipher_account(ident)
    source=Path(spec.root).parent;info=source.lstat()
    source_proof={"site":ident,"fingerprint":"b"*64,"source_device":info.st_dev,"source_inode":info.st_ino}
    # Fixture-only service/host inventory and locks. Real mount, memory,
    # permission, child, encryption, journal and candidate checks remain.
    services={"fixture":"no site service installed"};pair={"fixture":"same approved release"}
    def reserved(slug,fingerprint,*,worker=None):
        require(slug==spec.slug and fingerprint=="b"*64 and source.lstat().st_ino==info.st_ino,"fixture source changed")
        require_only_uid_process(site.pw_uid,worker)
        return source_proof
    admitted=1024*1024
    def material(slug,fingerprint,size,release,*,dedicated=False):
        require(dedicated and release==pair and size==admitted and ring.inspect(ident)==keyid,"dedicated fixture required")
        policy,_=maintenance.dedicated_context(size)
        return {"site":ident,"release":digest({"pair":pair,"confinement":policy}),"services":digest(services),
                "source":digest(reserved(slug,fingerprint)),"key_id":keyid,"destination":maintenance.private_storage(),
                "admitted_bytes":size,"dedicated_cipher_uid":cipher_uid},source_proof,ring
    with patch.multiple(maintenance,STORE=store,HISTORY=history,ARCHIVES=archives,
                        material=material,reserved_boundary=reserved,service_proof=lambda:services):
        job=uuid.uuid4().hex
        runtime=maintenance.Runtime(spec.slug,"b"*64,admitted,job,pair,dedicated=True)
        approved=digest(plan(material(spec.slug,"b"*64,admitted,pair,dedicated=True)[0]))
        result=backup(runtime,job,approved,confirmed=True)
        target=archives/(result["archive_id"]+".enc")
        require(result["files"]==2 and target.is_file() and runtime.published(runtime.expected,result)
                and maintenance.read_record(history/job/"transaction.json")["phase"]=="done"
                and stage_identity()==mount,"actual dedicated fixture backup not proved")
        restore=uuid.uuid4().hex;parent=ROOT/restore;parent.mkdir(mode=0o711);parent.chmod(0o711)
        snapshot=parent/"snapshot";snapshot.mkdir(mode=0o700);os.chown(snapshot,*site_ids)
        fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            restored=staged_restore(ident,restore,admitted,site_ids=site_ids,ring=ring,keyid=keyid,
                    boundary=lambda worker:reserved(spec.slug,"b"*64,worker=worker)==source_proof,
                    cipher_fd=fd,expected=result,guard=runtime.confinement)
            require(restored["files"]==2 and restored["manifest_sha256"]==result["manifest_sha256"],"restore receipt divergence")
        finally:os.close(fd)
        # Fixed site UID verification, not root plaintext access. Check actual
        # restored SQLite and file bytes without exposing them in CI logs.
        code="""import sqlite3,sys;from pathlib import Path
p=Path(sys.argv[1])
assert (p/'public/index.php').read_text()=='synthetic reserved-site backup'
with sqlite3.connect('file:'+str(p/'data/fixture.sqlite3')+'?mode=ro',uri=True) as d:
 assert d.execute('SELECT x FROM fixture').fetchone()==(42,)
"""
        proc=spawn(site_ids,(),[PYTHON,"-I","-B","-c",code,str(snapshot)],limit=admitted)
        try:poll_child(proc,site.pw_uid,deadline=time.monotonic()+10,guard=runtime.confinement)
        finally:terminate(proc)
        # Cleanup by actual maintenance adapter under the same UID guard.
        runtime.job=restore;runtime.stage=snapshot
        runtime.stage_id=maintenance.exact_folder(snapshot,0o700,site.pw_uid)
        runtime.parent_id=maintenance.exact_folder(parent,0o711)
        require(runtime.retire_plaintext(runtime.expected,restore) and stage_identity()==mount,"restore staging cleanup failed")
        require(runtime.published(runtime.expected,result),"prior encrypted archive changed")
        # Actual archive list and dedicated verification rehearsal path.
        # Only the reserved service/lock/release boundary is synthetic.
        import site_backup_verify_archive as verify_archive
        def fixture_lock(job,action,*,mutating=False):
            return action(pair)
        with patch.multiple(verify_archive,STORE=store,HISTORY=history,ARCHIVES=archives,VERIFY=store/"verification",
                            reserved_boundary=reserved,metadata_boundary=reserved,service_proof=lambda:services,system_keyring=lambda site:ring,
                            compatible_pair=lambda minimum:pair,locked=fixture_lock):
            list_job=str(uuid.uuid4());listing=verify_archive.list_archives(spec.slug,"b"*64,list_job)
            require(listing["verified_content"] is False and len(listing["archives"])==1
                    and listing["archives"][0]["archive_id"]==result["archive_id"],"recorded archive list differs")
            plan_job=str(uuid.uuid4());verification=verify_archive.verify_plan(spec.slug,"b"*64,result["archive_id"],plan_job)
            apply_job=str(uuid.uuid4())
            outcome=verify_archive.verify_apply(spec.slug,"b"*64,result["archive_id"],apply_job,verification["approval"],
                                               confirmed=True,snapshot=True)
            require(outcome=={"status":"verified","site":spec.slug,"archive_id":result["archive_id"],"live_unchanged":True}
                    and stage_identity()==mount and runtime.published(runtime.expected,result),"rehearsal proof differs")
            print("OK dedicated archive inventory and authenticated restoration rehearsal, journaled cleanup and unchanged original.",flush=True)
    print("OK real dedicated no-swap backup/restore candidate, PHP/SQLite contents verified by site UID, no plaintext left, protected journal.",flush=True)
if __name__=="__main__":main()
