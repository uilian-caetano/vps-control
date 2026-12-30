"""Actual disposable producer/cipher UID pipe and cancellation; never live QA."""
import fcntl,hashlib,json,os,pwd,resource,select,shutil,subprocess,sys,tempfile,uuid
from unittest.mock import patch
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/'installer/debian'))
from site_backup_keyring import CIPHER,Keyring,cipher_account
from site_backup_pipeline import capture as pipeline_capture
from site_backup_restore_pipeline import staged_restore
from site_backup_transaction import backup as transaction_backup,plan as backup_plan,digest as backup_digest
import site_backup_maintenance as maintenance
from site_backup_quiescence import process_start,require_only_uid_process
from site_backup_stream_worker import ROOT
from site_hosting_transaction import require
from site_specs import SiteSpec
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent'}
# Duplicate before mapping, even if input/gate/receipt already use FD 3 or 4.
WRAP="""import fcntl,os,resource,sys
n=int(sys.argv[1]); copies=[fcntl.fcntl(int(x),fcntl.F_DUPFD_CLOEXEC,20) for x in sys.argv[2:2+n]]
for index,fd in enumerate(copies): os.dup2(fd,index+3,inheritable=True)
for fd in copies: os.close(fd)
for fd in map(int,sys.argv[2:2+n]):
    if fd not in range(3,3+n): os.close(fd)
resource.setrlimit(resource.RLIMIT_FSIZE,(12*1024*1024,12*1024*1024))
os.execv(sys.argv[2+n],sys.argv[2+n:])"""
def launch(user,descs,command,**kw):
    return subprocess.Popen(['/usr/bin/python3','-I','-B','-c',WRAP,str(len(descs)),*map(str,descs),*map(str,command)],
        user=user[0],group=user[1],extra_groups=[],pass_fds=tuple(descs),env=ENV,**kw)
def wait(proc):
    require(proc.wait(timeout=25)==0,'UID child failed')
def stop(proc):
    if proc is not None:
        if proc.poll() is None:proc.kill()
        proc.wait(timeout=5)
def smoke():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VPS_CONTROL_CI_DISPOSABLE')=='1'
            and os.geteuid()==0 and Path('/.dockerenv').exists()
            and Path('/proc/1/comm').read_text().strip()!='systemd','disposable fixture required')
    spec=SiteSpec('fase4a','fase4a.test',local=True);site=pwd.getpwnam(spec.user)
    require(site.pw_shell=='/usr/sbin/nologin','fixture account invalid')
    require_only_uid_process(site.pw_uid)
    identity={'slug':spec.slug,'domain':spec.domain,'site_id':1,'created_at':1,'uid':site.pw_uid,'runtime':'php'}
    payload=b'private disposable fixture only'
    source=Path(spec.root)/'stream-fixture.txt'
    require(not source.exists() and not ROOT.exists(),'fixture collision')
    subprocess.run(['/usr/sbin/useradd','--system','--user-group','--no-create-home','--shell','/usr/sbin/nologin',CIPHER],check=True,timeout=15,env=ENV)
    try:
        uid,gid=cipher_account(identity);site_ids=(site.pw_uid,site.pw_gid);cipher_ids=(uid,gid)
        ROOT.mkdir(mode=0o711);ROOT.chmod(0o711)
        with source.open('xb') as out:out.write(payload)
        os.chown(source,site.pw_uid,site.pw_gid);source.chmod(0o600)
        with tempfile.TemporaryDirectory(dir='/run') as name:
            base=Path(name);ring=Keyring(base,0);keyid=ring.create(identity,confirmed=True)
            context=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()
            raw=json.dumps(identity,separators=(',',':'))
            worker=BASE/'installer/debian/site_backup_stream_worker.py'
            cipher=BASE/'src/bin/site-backup-cipher.php'
            def produce(allow,output):
                job=uuid.uuid4().hex;parent=ROOT/job;parent.mkdir(mode=0o711);parent.chmod(0o711)
                stage=parent/'snapshot';stage.mkdir(mode=0o700);os.chown(stage,*site_ids)
                gate_r,gate_w=os.pipe();receipt_r,receipt_w=os.pipe();a=b=None
                try:
                    a=launch(site_ids,[gate_r,receipt_w],['/usr/bin/python3','-I','-B',worker,raw,job,'65536'],
                             stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                    os.close(gate_r);gate_r=None;os.close(receipt_w);receipt_w=None
                    require(select.select([receipt_r],[],[],10)[0] and os.read(receipt_r,6)==b"ready\n",'producer startup/readiness failed')
                    require_only_uid_process(site.pw_uid,(a.pid,process_start(Path('/proc')/str(a.pid))))
                    if not allow:
                        os.close(gate_w);gate_w=None
                        require(a.wait(timeout=10)!=0 and a.stdout.read(1)==b'' and os.read(receipt_r,129)==b'','cancelled gate accepted')
                        return
                    key=ring.open_verified(identity,keyid)
                    try:
                        b=launch(cipher_ids,[key],['/usr/bin/php8.4',cipher,'encrypt',context],stdin=a.stdout,
                                 stdout=output,stderr=subprocess.DEVNULL)
                    finally:os.close(key)
                    a.stdout.close()
                    require(os.write(gate_w,b'1')==1,'handshake failed')
                    wait(a);wait(b)
                    receipt=os.read(receipt_r,129)
                    require(len(receipt)<=128 and receipt.endswith(b'\n'),'receipt invalid')
                    return json.loads(receipt)
                finally:
                    for fd in (gate_r,gate_w,receipt_r,receipt_w):
                        if fd is not None:os.close(fd)
                    stop(a);stop(b);require_only_uid_process(site.pw_uid)
                    # Synthetic CI tree only, no root data reads.
                    shutil.rmtree(parent)
            produce(False,None)
            archive=base/'encrypted.fixture'
            with archive.open('xb') as out:proof=produce(True,out)
            require(proof=={'files':1,'total_bytes':len(payload)} and archive.stat().st_size>len(payload),'capture proof invalid')
            def cipher_op(mode,output):
                with archive.open('rb') as encrypted:
                    key=ring.open_verified(identity,keyid)
                    try:proc=launch(cipher_ids,[key],['/usr/bin/php8.4',cipher,mode,context],stdin=encrypted,stdout=output,stderr=subprocess.DEVNULL)
                    finally:os.close(key)
                    try:wait(proc)
                    finally:stop(proc)
            with (base/'verify-output').open('xb') as out:cipher_op('verify',out)
            require((base/'verify-output').stat().st_size==0,'verify emitted plaintext')
            fd=os.memfd_create('fixture-only',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
            try:
                cipher_op('decode-stage',fd)
                require(0<os.fstat(fd).st_size<=1024*1024,'fixture archive too large')
                seals=fcntl.F_SEAL_SEAL|fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_WRITE
                fcntl.fcntl(fd,fcntl.F_ADD_SEALS,seals);os.lseek(fd,0,os.SEEK_SET)
                code='import os,sys,json;sys.path.insert(0,sys.argv[1]);from site_backup_manifest import verify_archive;print(json.dumps(verify_archive(os.fdopen(3,"rb"),json.loads(sys.argv[2]))))'
                proc=launch(site_ids,[fd],['/usr/bin/python3','-I','-B','-c',code,BASE/'installer/debian',raw],
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                try:
                    receipt,_=proc.communicate(timeout=15)
                    require(proc.returncode==0 and len(receipt)<=128 and json.loads(receipt)==proof,'manifest proof differs')
                finally:stop(proc)
            finally:os.close(fd)
            # Exercise actual production candidate pipeline (not just a
            # hand-built fixture). No live systemd/backup publication.
            job=uuid.uuid4().hex;parent=ROOT/job;parent.mkdir(mode=0o711);parent.chmod(0o711)
            stage=parent/'snapshot';stage.mkdir(mode=0o700);os.chown(stage,*site_ids)
            candidate=base/'pipeline.fixture';fd=os.open(candidate,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            try:
                boundary=lambda worker:require_only_uid_process(site.pw_uid,worker)
                # Github checkout in the Docker bind mount is not root-owned.
                # Copy only reviewed repository code to a root-owned fixture
                # with the same installed modes, never weaken production proof.
                with tempfile.TemporaryDirectory(prefix='cdns-backup-code-',dir='/run') as path:
                    app=Path(path);app.chmod(0o755)
                    for directory in ('installer','installer/debian','src','src/bin','src/app'):
                        target=app/directory;target.mkdir(mode=0o755);target.chmod(0o755)
                    files=list((BASE/'installer/debian').glob('*.py'))+[BASE/'src/bin/site-backup-cipher.php',BASE/'src/app/SiteBackupCipher.php']
                    for source_code in files:
                        target=app/source_code.relative_to(BASE)
                        require(source_code.is_file() and not source_code.is_symlink(),'fixture code link')
                        shutil.copyfile(source_code,target);target.chmod(0o644)
                    artifact=pipeline_capture(identity,job,65536,site_ids=site_ids,ring=ring,keyid=keyid,
                                              boundary=boundary,cipher_fd=fd,app=app)
                    # First candidate stage is synthetic and finished. Remove it
                    # before testing the journaled maintenance adapter itself.
                    require_only_uid_process(site.pw_uid);shutil.rmtree(parent)
                    storage=base/'store';history=storage/'jobs';archives=storage/'archives'
                    for folder in (storage,history,archives):folder.mkdir(mode=0o700)
                    stat_source=Path(spec.root).parent.stat()
                    source_proof={'site':identity,'fingerprint':'b'*64,'source_device':stat_source.st_dev,'source_inode':stat_source.st_ino}
                    protected={'fixture':'no systemd service mutation'}
                    releases={'active':243,'rollback':242}
                    def reserved(slug,fingerprint,*,worker=None):
                        require(slug==spec.slug and fingerprint==source_proof['fingerprint'],'wrong fixture identity')
                        require_only_uid_process(site.pw_uid,worker)
                        return source_proof
                    def material(slug,fingerprint,admitted,pair,*,dedicated=False):
                        require(not dedicated,'legacy fixture requires legacy mode')
                        require(pair==releases and ring.inspect(identity)==keyid and not any(ROOT.iterdir()),'fixture boundary differs')
                        return {'site':identity,'release':backup_digest(pair),'services':backup_digest(protected),
                                'source':backup_digest(reserved(slug,fingerprint)),'key_id':keyid,
                                'destination':maintenance.private_storage(),'admitted_bytes':admitted,
                                'dedicated_cipher_uid':uid},source_proof,ring
                    # The real host lock/production service and inventory proofs
                    # are not present in this disposable container. Substitute
                    # only their synthetic evidence, exercise real filesystem,
                    # child pipeline, UID stage cleanup and transaction journal.
                    with patch.multiple(maintenance,APP=app,STORE=storage,HISTORY=history,ARCHIVES=archives,
                                        reserved_boundary=reserved,service_proof=lambda:protected,material=material):
                        def runjob(job):
                            runtime=maintenance.Runtime(spec.slug,'b'*64,65536,job,releases)
                            approved=backup_digest(backup_plan(material(spec.slug,'b'*64,65536,releases)[0]))
                            return transaction_backup(runtime,job,approved,confirmed=True)
                        success=uuid.uuid4().hex;result=runjob(success)
                        published=archives/(result['archive_id']+'.enc')
                        require(published.is_file() and hashlib.sha256(published.read_bytes()).hexdigest()==result['cipher_sha256']
                                and maintenance.read_record(history/success/'transaction.json')['phase']=='done'
                                and not any(ROOT.iterdir()),'journaled backup not published')
                        # Restore ONLY a private candidate from the actual
                        # authenticated artifact; no live site path is changed.
                        restore_job=uuid.uuid4().hex
                        restore_parent=ROOT/restore_job;restore_parent.mkdir(mode=0o711);restore_parent.chmod(0o711)
                        restored=restore_parent/'snapshot';restored.mkdir(mode=0o700);os.chown(restored,*site_ids)
                        reader=os.open(published,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
                        try:
                            proof=staged_restore(identity,restore_job,65536,site_ids=site_ids,ring=ring,keyid=keyid,
                                  boundary=boundary,cipher_fd=reader,expected=result,app=app)
                            require(proof=={'files':result['files'],'total_bytes':result['bytes'],'manifest_sha256':result['manifest_sha256']},
                                    'restored candidate receipt differs')
                            probe=launch(site_ids,[],['/usr/bin/python3','-I','-B','-c',
                                'import hashlib,sys;from pathlib import Path;print(hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest())',
                                restored/'public/stream-fixture.txt'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                            try:
                                output,_=probe.communicate(timeout=10)
                                require(probe.returncode==0 and output.decode().strip()==hashlib.sha256(payload).hexdigest(),'restored UID data invalid')
                            finally:stop(probe)
                            require_only_uid_process(site.pw_uid)
                            require(source.is_file() and source.stat().st_size==len(payload),'live fixture changed')
                        finally:
                            os.close(reader);shutil.rmtree(restore_parent)
                        # Deliberately modified ciphertext must be refused
                        # before nonroot stage has written anything.
                        corrupt=base/'corrupt.fixture';corrupt.write_bytes(published.read_bytes()+b'!');corrupt.chmod(0o600)
                        bad_job=uuid.uuid4().hex;bad_parent=ROOT/bad_job;bad_parent.mkdir(mode=0o711);bad_parent.chmod(0o711)
                        bad_stage=bad_parent/'snapshot';bad_stage.mkdir(mode=0o700);os.chown(bad_stage,*site_ids)
                        reader=os.open(corrupt,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
                        try:
                            try:staged_restore(identity,bad_job,65536,site_ids=site_ids,ring=ring,keyid=keyid,boundary=boundary,cipher_fd=reader,expected=result,app=app)
                            except RuntimeError:pass
                            else:raise RuntimeError('tampered restore accepted')
                            require(not any(bad_stage.iterdir()),'tampered archive modified candidate')
                        finally:os.close(reader)
                        reader=os.open(published,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
                        try:
                            try:staged_restore(identity,bad_job,65536,site_ids=site_ids,ring=ring,keyid=keyid,boundary=boundary,cipher_fd=reader,expected={**result,'manifest_sha256':'0'*64},app=app)
                            except RuntimeError:pass
                            else:raise RuntimeError('incorrect manifest receipt accepted')
                            require(not any(bad_stage.iterdir()),'manifest mismatch modified candidate')
                        finally:os.close(reader);shutil.rmtree(bad_parent)
                        print('OK authenticated encrypted backup restored to private site UID candidate, tamper/manifest mismatch rejected, live site unchanged.',flush=True)
                        # Deliberately collide with an unrelated existing archive:
                        # no overwrite, no plaintext stage, candidate preserved.
                        failed=uuid.uuid4().hex
                        context=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()
                        sentinel=archives/(hashlib.sha256((failed+context).encode()).hexdigest()+'.enc')
                        sentinel.write_bytes(b'synthetic sentinel');sentinel.chmod(0o600)
                        try:runjob(failed)
                        except RuntimeError:pass
                        else:raise RuntimeError('existing backup overwritten')
                        require(sentinel.read_bytes()==b'synthetic sentinel' and (history/failed/'candidate.enc').is_file()
                                and maintenance.read_record(history/failed/'transaction.json')['phase']=='review'
                                and not any(ROOT.iterdir()),'uncertain commit evidence lost')
                        require(hashlib.sha256(published.read_bytes()).hexdigest()==result['cipher_sha256'],'prior archive changed')
                    print('OK journaled candidate transaction, actual UID cleanup, no-overwrite publication and uncertain ciphertext preservation (synthetic service boundary).',flush=True)
                require(artifact['site']==identity and artifact['files']==1 and artifact['bytes']==len(payload)
                        and artifact['cipher_sha256']==hashlib.sha256(candidate.read_bytes()).hexdigest(),
                        'actual pipeline artifact mismatch')
            finally:
                os.close(fd);require_only_uid_process(site.pw_uid)
                if parent.exists():shutil.rmtree(parent)
            print('OK root candidate pipeline: two UID gate, readonly ciphertext descriptor, sealed nonroot manifest receipt and ciphertext digest.',flush=True)
            require_only_uid_process(site.pw_uid)
    finally:
        source.unlink(missing_ok=True)
        if ROOT.exists():ROOT.rmdir()
        subprocess.run(['/usr/sbin/userdel',CIPHER],check=True,timeout=15,env=ENV)
    print('OK real site UID gate cancellation and ZIP pipe to distinct cipher UID; authenticated envelope, sealed manifest verification, idle proof.',flush=True)
if __name__=='__main__':smoke()
