"""Direct root QA adapter: authorized backup of inactive reserved site only.

Requires pre-provisioned cipher UID, private key and storage; no key creation,
service stop/start, published site capture, archive deletion or restore.
No panel endpoint in this build.
"""
import hashlib,json,os,pwd,re,stat,time
from pathlib import Path
from site_backup_child import APP,PYTHON,spawn,terminate,trusted_entry
from site_backup_keyring import system_keyring,cipher_account
from site_backup_quiescence import reserved_boundary,require_only_uid_process
from site_backup_pipeline import capture,admission,poll_child,limits
from site_backup_cgroup import prove as prove_cgroup,stage_identity,admit as admit_cgroup,plan_policy,check_children
from site_backup_stream_worker import ROOT as STAGE
from site_backup_transaction import backup,digest,plan,MAX_BACKUP_HISTORY,extended_sqlite_supported,JOB as COMPACT
from site_hosting_transaction import require,directory,journal,sync_directory
from site_hosting_tls_transaction import read_record
from site_removal_quarantine import no_nested_mounts,decode_mount_path
from site_redis_maintenance import locked,pressure
from site_dependency_maintenance import service_proof
from site_publication_journal import JOB
from activate_hosting_site import hosting_capacity_inventory,read_ips
from hosting_runtime import available_memory
from release_compatibility import compatible_pair

STORE=Path('/var/lib/vps-control-hosting/site-backups')
HISTORY=STORE/'jobs'
ARCHIVES=STORE/'archives'
MINIMUM=254
SHA=re.compile(r'[a-f0-9]{64}\Z')
def exact_folder(path,mode,uid=0):
    path=Path(path);i=path.lstat()
    require(path.resolve()==path and stat.S_ISDIR(i.st_mode) and i.st_uid==uid
            and stat.S_IMODE(i.st_mode)==mode,'diretório de backup não comprovado')
    return (i.st_dev,i.st_ino)
def private_storage():
    for p in (STORE,HISTORY,ARCHIVES):exact_folder(p,0o700)
    require(HISTORY.stat().st_dev==ARCHIVES.stat().st_dev,'arquivo e journal em filesystems divergentes')
    return digest({'store':exact_folder(STORE,0o700),'history':exact_folder(HISTORY,0o700),
                   'archives':exact_folder(ARCHIVES,0o700)})
def tmpfs(path,mountinfo,swaps):
    path=Path(path);matches=[]
    for line in mountinfo.splitlines():
        fields=line.split();require(len(fields)>=10 and '-' in fields,'mountinfo inconclusivo')
        sep=fields.index('-');point=Path(decode_mount_path(fields[4]))
        if point==path or point in path.parents:matches.append((len(point.parts),point,fields[sep+1]))
    require(matches,'mount de staging inconclusivo')
    depth=max(row[0] for row in matches);top=[r for r in matches if r[0]==depth]
    require(len(top)==1 and top[0][2]=='tmpfs','staging exige tmpfs')
    # Linux memfd is shmem too; a noswap flag on /run alone is insufficient.
    lines=swaps.splitlines();require(len(lines)==1 and lines[0].split()[:1]==['Filename'],'swap ativo ou inconclusivo; backup não admitido')
    return True
def stage_storage():
    exact_folder(STAGE,0o711)
    require(not any(STAGE.iterdir()),'staging anterior exige revisão')
    return tmpfs(STAGE,Path('/proc/self/mountinfo').read_text(),Path('/proc/swaps').read_text())
def free(path):
    info=os.statvfs(path);return info.f_bavail*info.f_frsize

def dedicated_context(admitted):
    proof=prove_cgroup()
    plain,_=limits(admitted)
    admit_cgroup(admitted,plain,proof)
    identity=stage_identity()
    return plan_policy(proof),identity

def material(slug,fingerprint,admitted,pair,*,dedicated=False):
    require(pair==compatible_pair(MINIMUM),'releases de backup divergentes')
    source=reserved_boundary(slug,fingerprint);ident=source['site']
    ring=system_keyring(ident);keyid=ring.inspect(ident)
    cipher_ids=cipher_account(ident);require_only_uid_process(cipher_ids[0])
    destination=private_storage()
    if dedicated:
        policy, _=dedicated_context(admitted)
        release=digest({'pair':pair,'confinement':policy})
    else:
        stage_storage();release=digest(pair)
    workers,limits,optional=hosting_capacity_inventory(read_ips())
    require(pressure()<1.0,'pressão de memória exige aguardar')
    admission(admitted,available_memory(),free(STAGE),free(ARCHIVES),workers=workers,python_mib=sum(limits),optional_mib=optional.total)
    return {'site':ident,'release':release,'services':digest(service_proof()),
            'source':digest(source),'key_id':keyid,'destination':destination,
            'admitted_bytes':admitted,'dedicated_cipher_uid':cipher_ids[0]},source,ring

def check_history(job):
    require(COMPACT.fullmatch(job),'job de backup inválido')
    entries=list(HISTORY.iterdir());require(len(entries)<MAX_BACKUP_HISTORY,'histórico de backup exige retenção revisada')
    for p in entries:
        require(COMPACT.fullmatch(p.name) and p.name!=job,'histórico de backup desconhecido ou repetido')
        exact_folder(p,0o700)
        require(read_record(p/'transaction.json').get('phase') in ('done','rolled_back'),'backup anterior exige revisão')
    return HISTORY/job

def file_identity(path):
    i=Path(path).lstat()
    require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and stat.S_IMODE(i.st_mode)==0o600
            and i.st_nlink==1,'candidato de backup não comprovado')
    return (i.st_dev,i.st_ino)
def cipher_hash(path,expected):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        before=os.fstat(fd);require((before.st_dev,before.st_ino)==expected and stat.S_ISREG(before.st_mode)
                                    and before.st_uid==0 and stat.S_IMODE(before.st_mode)==0o600 and before.st_nlink==1,
                                    'ciphertext divergente')
        require(0<before.st_size<=265*1024*1024,'ciphertext excede limite')
        h=hashlib.sha256();count=0
        while True:
            chunk=os.read(fd,65536)
            if not chunk:break
            count+=len(chunk);require(count<=before.st_size,'ciphertext mudou');h.update(chunk)
        after=os.fstat(fd)
        require(count==before.st_size and (before.st_size,before.st_mtime_ns,before.st_ctime_ns,before.st_nlink)==
                (after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_nlink),'ciphertext mudou')
        return h.hexdigest()
    finally:os.close(fd)
class Runtime:
    def __init__(self,slug,fingerprint,admitted,job,pair,*,dedicated=False):
        self.slug=slug;self.fingerprint=fingerprint;self.admitted=admitted;self.job=job;self.pair=pair
        self.dedicated=dedicated;self.mount_identity=None;self.policy=None
        self.folder=check_history(job);self.candidate=self.folder/'candidate.enc';self.stage=STAGE/job/'snapshot'
        self.cipher_id=None;self.stage_id=None;self.parent_id=None;self.ring=None;self.expected=None
    def preflight(self):
        self.expected,self.source,self.ring=material(self.slug,self.fingerprint,self.admitted,self.pair,dedicated=self.dedicated)
        if self.dedicated:
            self.policy,self.mount_identity=dedicated_context(self.admitted)
        user=pwd.getpwnam('vps-site-'+self.slug);require(user.pw_uid==self.expected['site']['uid'],'UID divergente')
        self.site_ids=(user.pw_uid,user.pw_gid)
        return self.expected
    def record(self,row,*,initial):
        if initial:
            self.folder.mkdir(mode=0o700);sync_directory(HISTORY)
        journal(self.folder/'transaction.json',row,initial=initial)
    def confinement(self,children):
        require(self.dedicated and self.policy is not None and self.mount_identity is not None,
                'isolamento de backup não comprovado')
        current=check_children(children)
        require(plan_policy(current)==self.policy and stage_identity(empty=False)==self.mount_identity,
                'isolamento de backup mudou')
        return True
    def boundary(self,expected,worker=None):
        if self.dedicated:
            require(self.mount_identity is not None and stage_identity(empty=False)==self.mount_identity,
                    'mount de backup mudou')
        return (digest(reserved_boundary(self.slug,self.fingerprint,worker=worker))==expected['source']
                and digest(service_proof())==expected['services'])
    def quiesce(self,expected):return self.boundary(expected)
    def quiescent(self,expected):return self.boundary(expected)
    def resume(self,expected):return self.boundary(expected)
    def services_restored(self,expected):return self.boundary(expected)
    def capture_encrypt(self,expected,job):
        require(job==self.job and plan(material(self.slug,self.fingerprint,self.admitted,self.pair,dedicated=self.dedicated)[0])==expected,'plano de backup mudou')
        self.stage.parent.mkdir(mode=0o711);self.stage.parent.chmod(0o711)
        self.parent_id=exact_folder(self.stage.parent,0o711)
        self.stage.mkdir(mode=0o700);os.chown(self.stage,*self.site_ids)
        self.stage_id=exact_folder(self.stage,0o700,self.site_ids[0])
        fd=os.open(self.candidate,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        try:
            self.cipher_id=file_identity(self.candidate)
            require(self.cipher_id==(os.fstat(fd).st_dev,os.fstat(fd).st_ino),'candidato mudou')
            journal(self.folder/'assets.json',{'stage':self.stage_id,'parent':self.parent_id,'cipher':self.cipher_id},initial=True)
            return capture(expected['site'],job,self.admitted,site_ids=self.site_ids,ring=self.ring,keyid=expected['key_id'],
                           boundary=lambda worker:self.boundary(expected,worker),cipher_fd=fd,app=APP,
                           guard=self.confinement if self.dedicated else None,deadline=time.monotonic()+120,
                           extended_sqlite=extended_sqlite_supported(self.pair))
        finally:os.close(fd)
    def verify_candidate(self,expected,proof):
        return self.cipher_id is not None and private_storage()==expected['destination'] and cipher_hash(self.candidate,self.cipher_id)==proof['cipher_sha256']
    def retire_plaintext(self,expected,job):
        require(job==self.job and self.boundary(expected),'fronteira de staging não comprovada')
        if not os.path.lexists(self.stage.parent):return self.parent_id is None
        require(self.parent_id is not None and exact_folder(self.stage.parent,0o711)==self.parent_id
                and self.stage_id is not None and exact_folder(self.stage,0o700,self.site_ids[0])==self.stage_id,
                'staging exige revisão')
        no_nested_mounts(self.stage.parent,Path('/proc/self/mountinfo').read_text())
        worker=trusted_entry(APP,'installer/debian/site_backup_cleanup_worker.py')
        if self.dedicated:self.confinement({})
        proc=spawn(self.site_ids,(),[PYTHON,'-I','-B',worker,json.dumps(expected['site'],separators=(',',':')),job,*map(str,self.stage_id)],limit=1024*1024)
        try:poll_child(proc,self.site_ids[0],deadline=time.monotonic()+45,guard=self.confinement if self.dedicated else None)
        finally:terminate(proc)
        require(exact_folder(self.stage,0o700,self.site_ids[0])==self.stage_id and not any(self.stage.iterdir()),'staging não retirado')
        self.stage.rmdir();require(exact_folder(self.stage.parent,0o711)==self.parent_id,'pasta de estágio divergente')
        self.stage.parent.rmdir();self.stage_id=self.parent_id=None
        return self.boundary(expected)
    def commit_candidate(self,expected,proof):
        require(self.verify_candidate(expected,proof),'candidato não comprovado')
        target=ARCHIVES/(proof['archive_id']+'.enc')
        # Atomic no-overwrite publication. If either operation is uncertain
        # the transaction's committing phase preserves all ciphertext.
        os.link(self.candidate,target,follow_symlinks=False)
        sync_directory(ARCHIVES)
        a=self.candidate.lstat();b=target.lstat()
        require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)==self.cipher_id and a.st_nlink==b.st_nlink==2,'publicação inconclusiva')
        self.candidate.unlink();sync_directory(self.folder)
        return self.published(expected,proof)
    def published(self,expected,proof):
        target=ARCHIVES/(proof['archive_id']+'.enc')
        return not os.path.lexists(self.candidate) and private_storage()==expected['destination'] and cipher_hash(target,self.cipher_id)==proof['cipher_sha256']
    def discard_unpublished_exact(self,expected,job,proof):
        require(job==self.job and self.boundary(expected),'fronteira de descarte inconclusiva')
        if not os.path.lexists(self.candidate):return self.cipher_id is None
        require(self.cipher_id is not None and file_identity(self.candidate)==self.cipher_id,'candidato exige revisão')
        if proof is not None:require(self.verify_candidate(expected,proof),'hash de candidato divergente')
        self.candidate.unlink();sync_directory(self.folder);return True
def backup_plan(slug,fingerprint,admitted,job,*,dedicated=False):
    require(JOB.fullmatch(job),'job inválido')
    def action(pair):
        check_history(job.replace('-',''));state,_,_=material(slug,fingerprint,admitted,pair,dedicated=dedicated)
        return {'site':slug,'admitted_bytes':admitted,'approval':digest(plan(state))}
    return locked(job,action)
def backup_apply(slug,fingerprint,admitted,job,approved,*,confirmed=False,snapshot=False,dedicated=False):
    require(confirmed is True and snapshot is True and JOB.fullmatch(job) and SHA.fullmatch(approved),'confirmação de backup obrigatória')
    return locked(job,lambda pair:backup(Runtime(slug,fingerprint,admitted,job.replace('-',''),pair,dedicated=dedicated),
                                        job.replace('-',''),approved,confirmed=True),mutating=True)
