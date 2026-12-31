"""Explicit disposable two-account QA end-to-end test, never production.

Uses its own SQLite fixture, not the panel inventory. Real test accounts have
unique .test identities; uploaded fixture files are quarantined and UIDs
retired. No external ports, DNS, administrative SSH or existing site data.
Run only from a reviewed installed QA build with root operator confirmation.
"""
import argparse,fcntl,grp,json,os,pwd,re,secrets,sqlite3,stat,subprocess,sys,tempfile,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind_site_inventory as inventory
import provision_site_account as accounts
from site_specs import SiteSpec
from site_publication_inventory import load
from site_sftp_identity import STATE,require_revoked,verify_registered,live_identity
from site_sftp_store import read_registry,read_bytes
from site_sftp_lifecycle import mutate,Runtime,histories,CONFIG,UNITS
from site_sftp_files import verify_actual
from site_sftp_registry import validate
from site_publication_journal import JOB
import site_sftp_systemd as system
from site_sftp_sshd import verify_hostkey,HOST
from site_removal_quarantine import quarantine
from site_hosting_transaction import require,directory,journal,sync_directory
from activate_hosting_site import LOCK

APP=Path('/opt/vps-control-panel')
REPORTS=Path('/var/lib/vps-control-sftp-smoke')


def job():return str(uuid.uuid4())


def qa_boundary(confirm,*,review_only=False):
    require(confirm is True and os.geteuid()==0 and Path(__file__).resolve().parent==APP/'installer/debian','ensaio exige release QA instalada e confirmacao root')
    require(Path('/proc/1/comm').read_text().strip()=='systemd','systemd obrigatorio')
    qa_update_window(Path('/var/lib/vps-control-qa-updater/auto.json'),review_only=review_only)


def qa_update_window(auto,*,review_only=False,now=None):
    auto=Path(auto);info=auto.lstat();now=int(time.time()) if now is None else now
    owner=os.geteuid()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==owner and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o640 and 0<info.st_size<=4096,'estado QA invalido')
    value=json.loads(auto.read_text());require(isinstance(value,dict) and value.get('status')=='waiting' and value.get('enabled') is True and type(value.get('next_check')) is int and value['next_check']>=0,'estado QA invalido')
    if review_only is True:
        # Clear of the proved marker never changes a package or service. The
        # worker holds both maintenance locks and also checks queue_idle.
        flag=auto.parent/'auto-enabled';info=flag.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==owner and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==0o640 and info.st_size==8 and flag.read_bytes()==b'qa-only\n'
                and not os.path.lexists(auto.parent/'auto-running'),'atualizacao QA em curso ou desativada')
    else:require(value['next_check']>=now+180,'aguarde proxima atualizacao QA antes do ensaio')


def preflight(confirm):
    qa_boundary(confirm)
    if os.path.lexists(STATE):require(not read_registry(STATE),'ensaio exige inventario SFTP vazio');histories(STATE)
    Runtime().verify([])


def locked(action):
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        i=os.fstat(fd);require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and not i.st_mode&0o022,'trava manutencao insegura')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);af=accounts.state_lock()
        try:return action()
        finally:os.close(af)
    finally:os.close(fd)


def create_fixture(path,sites):
    panel=pwd.getpwnam(inventory.PANEL)
    with sqlite3.connect(path) as db:
        db.execute('PRAGMA application_id=0x56505343');db.execute('PRAGMA user_version=5')
        db.execute('CREATE TABLE sites(id INTEGER PRIMARY KEY, created_at INTEGER, primary_domain TEXT, local_only INTEGER, state TEXT, slug TEXT UNIQUE)')
        db.execute('CREATE TABLE site_domains(site_id INTEGER,domain TEXT UNIQUE)')
        for n,site in enumerate(sites,1):
            db.execute('INSERT INTO sites VALUES(?,?,?,?,?,?)',(n,int(time.time()),site.domain,1,'reserved',site.slug));db.execute('INSERT INTO site_domains VALUES(?,?)',(n,site.domain))
    path.chmod(0o600);os.chown(path,panel.pw_uid,panel.pw_gid);sync_directory(path.parent)


def client_options(key,known):
    return ['-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile='+str(known),'-o','ConnectTimeout=5','-o','ConnectionAttempts=1','-i',str(key)]


def sftp(site,key,known,commands,*,success):
    result=subprocess.run(['/usr/bin/sftp','-q','-b','-','-P','2222',*client_options(key,known),site.user+'@127.0.0.1'],input=commands,text=True,capture_output=True,timeout=15)
    require((result.returncode==0)==success,'resultado SFTP inesperado')
    return result.stdout


def shell_denied(site,key,known):
    result=subprocess.run(['/usr/bin/ssh','-T','-p','2222',*client_options(key,known),site.user+'@127.0.0.1','id'],text=True,capture_output=True,timeout=10)
    require(result.returncode!=0,'shell nao foi negado')


def retire(target):
    site=target.site;require_revoked(site)
    record=accounts.read_manifest(accounts.manifest_path(site.slug));accounts.verify(site,record)
    accounts.write_manifest(accounts.manifest_path(site.slug),{**record,'status':'needs_review'})
    moved=quarantine(target,record['uid'],grp.getgrnam('www-data').gr_gid,job())
    accounts.write_manifest(accounts.manifest_path(site.slug),{**record,'status':'retired'})
    require(not Path(site.root).exists(),'diretorio de ensaio ainda ativo')
    return moved['destination']


def execute(confirm):
    preflight(confirm);directory(REPORTS.parent)
    if not os.path.lexists(REPORTS):REPORTS.mkdir(mode=0o700)
    directory(REPORTS,private=True);folder=REPORTS/job();folder.mkdir(mode=0o700);directory(folder,private=True)
    database=folder/'fixture.sqlite3';report=folder/'report.json';sites=[SiteSpec('sftpqa'+secrets.token_hex(4), 'sftpqa'+secrets.token_hex(6)+'.test',local=True) for _ in range(2)]
    result={'status':'preparing','sites':[s.slug for s in sites]};journal(report,result,initial=True)
    previous=inventory.DATABASE;created=[];targets=[]
    try:
        create_fixture(database,sites);inventory.DATABASE=database
        for site in sites:
            locked(lambda:accounts.install(site));created.append(site);targets.append(load(site.slug)[0])
        with tempfile.TemporaryDirectory(prefix='sftp-qa-') as temporary:
            tmp=Path(temporary);keys=[tmp/'a',tmp/'b'];known=tmp/'known_hosts';payloads=[tmp/'a.txt',tmp/'b.txt']
            for index,key in enumerate(keys):
                subprocess.run(['/usr/bin/ssh-keygen','-q','-t','ed25519','-N','','-f',str(key)],check=True,timeout=10)
                mutate(sites[index].slug,targets[index].fingerprint,key.with_suffix('.pub').read_text().rstrip('\n'),job(),confirm=True)
            known.write_text('[127.0.0.1]:2222 '+verify_hostkey(HOST));known.chmod(0o600)
            for i,site in enumerate(sites):
                payload=payloads[i];payload.write_text('qa-sftp-fixture-'+str(i));name=payload.name
                sftp(site,keys[i],known,'put '+str(payload)+' /public/'+name+'\nls /\n',success=True)
                observed=Path(site.root)/name;record=accounts.read_manifest(accounts.manifest_path(site.slug))
                require(observed.read_bytes()==payload.read_bytes() and observed.stat().st_uid==record['uid'],'upload nao pertence ao site')
            sftp(sites[0],keys[0],known,'get /public/b.txt '+str(tmp/'cross')+'\n',success=False)
            sftp(sites[1],keys[1],known,'get /public/a.txt '+str(tmp/'cross')+'\n',success=False)
            sftp(sites[1],keys[0],known,'ls /\n',success=False)
            sftp(sites[0],keys[0],known,'symlink /public/a.txt /public/unsafe\n',success=False)
            shell_denied(sites[0],keys[0],known)
            mutate(sites[0].slug,targets[0].fingerprint,None,job(),confirm=True)
            sftp(sites[0],keys[0],known,'ls /\n',success=False)
            sftp(sites[1],keys[1],known,'ls /public\n',success=True)
            mutate(sites[1].slug,targets[1].fingerprint,None,job(),confirm=True)
        require(not read_registry(STATE),'revogacao incompleta');Runtime().verify([])
        for target in targets:locked(lambda:retire(target))
        journal(report,{**result,'status':'done','upload':True,'cross_denied':True,'wrong_key_denied':True,'symlink_denied':True,'shell_denied':True,'revocation':True})
        database.unlink();sync_directory(folder)
        print(json.dumps({'status':'done','two_sites':True,'cross_denied':True,'revocation':True},separators=(',',':')))
    except BaseException:
        # Preserve fixture DB/UIDs/transaction state for review. Never blindly
        # revoke a partially configured or unknown runtime after an error.
        journal(report,{**result,'status':'review','created':[s.slug for s in created]});raise
    finally:inventory.DATABASE=previous


def recovery_sites(report,rows,lifecycle):
    """Only the exact disposable two-site fixture and initial failed grant."""
    require(isinstance(report,dict) and report.get('status')=='review' and set(report)=={'status','sites','created'},'relatorio QA divergente')
    names=report['sites']
    require(isinstance(names,list) and len(names)==2 and all(isinstance(n,str) and re.fullmatch(r'sftpqa[0-9a-f]{8}',n) for n in names)
            and len(set(names))==2 and report['created']==names,'identidades de ensaio divergentes')
    require(len(rows)==2 and all(len(r)==4 and r[0] in names and isinstance(r[1],str)
            and re.fullmatch(r'sftpqa[0-9a-f]{12}\.test',r[1]) and r[2:]==(1,'reserved') for r in rows),'inventario fixture divergente')
    require({r[0] for r in rows}==set(names),'fixture incompleta')
    require(isinstance(lifecycle,dict) and set(lifecycle)=={'status','old','new'} and lifecycle['status']=='review'
            and lifecycle['old']==[],'operacao anterior nao e grant inicial')
    new=validate(lifecycle['new'])
    require(len(new)==1 and new[0]['slug']==names[0] and new[0]['local'] is True
            and (new[0]['slug'],new[0]['domain'],1,'reserved') in rows,'grant nao pertence ao fixture')
    return names,new


def recover(report_id,transaction_id,confirm):
    """Explicit rollback of the single initial QA grant, not a generic replay."""
    qa_boundary(confirm);require(JOB.fullmatch(report_id) and JOB.fullmatch(transaction_id),'ids de recuperacao invalidos')
    directory(REPORTS,private=True);folder=REPORTS/report_id;directory(folder,private=True)
    directory(STATE,private=True);history=STATE/'transactions';directory(history,private=True)
    tx=history/transaction_id;directory(tx,private=True)
    require(list(history.iterdir())==[tx],'historico SFTP adicional; revisao')
    report_path=folder/'report.json';marker=tx/'lifecycle.json';db_path=folder/'fixture.sqlite3'
    def action():
        report=json.loads(read_bytes(report_path,0o600,8192));value=json.loads(read_bytes(marker,0o600))
        inventory.safe_database(db_path)
        with inventory.connect(db_path,True) as fdb:
            rows=fdb.execute('SELECT slug,primary_domain,local_only,state FROM sites ORDER BY id').fetchall()
        names,new=recovery_sites(report,rows,value)
        # Independently exclude all actual panel sites and domains.
        inventory.safe_database(inventory.DATABASE)
        with inventory.connect(inventory.DATABASE,True) as real:
            for slug,domain,_,_ in rows:
                require(real.execute('SELECT 1 FROM sites WHERE slug=? OR primary_domain=?',(slug,domain)).fetchone() is None
                        and real.execute('SELECT 1 FROM site_domains WHERE domain=?',(domain,)).fetchone() is None,'site real encontrado')
        require(read_registry(STATE)==[] and not os.path.lexists(tx/'rollback'),'registro ou rollback anterior existe')
        forward=tx/'forward';directory(forward,private=True)
        require(json.loads(read_bytes(forward/'transaction.json',0o600)).get('status')=='staged','projecao forward nao comprovada')
        verify_actual(CONFIG,UNITS,new);system.require_stopped()
        original=inventory.DATABASE
        try:
            inventory.DATABASE=db_path
            targets=[load(slug)[0] for slug in names]
            verify_registered(new,live_identity)
            # Exact bind proof; never force-unmount an unknown resource.
            for site in system.sites(new):system.verify_mount_unit(site);system.check_mount(site)
            Runtime().restore([],new,tx/'rollback');Runtime().verify([])
            require(read_registry(STATE)==[],'registro SFTP nao vazio')
            journal(marker,{**value,'status':'rolled_back'})
            for target in targets:retire(target)
            archived=folder/'recovered.sqlite3';require(not os.path.lexists(archived),'fixture arquivada existente')
            os.rename(db_path,archived);sync_directory(folder)
            journal(report_path,{**report,'status':'recovered','rollback_proven':True,'fixtures_retired':True})
        finally:inventory.DATABASE=original
    locked(action)
    print('OK rollback QA comprovado; dois fixtures aposentados e arquivados')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm-qa',action='store_true');p.add_argument('--recover-report');p.add_argument('--recover-transaction');a=p.parse_args()
    try:
        if a.recover_report or a.recover_transaction:
            require(isinstance(a.recover_report,str) and isinstance(a.recover_transaction,str),'informe ambos os ids')
            recover(a.recover_report,a.recover_transaction,a.confirm_qa)
        else:execute(a.confirm_qa)
    except (OSError,RuntimeError,ValueError,sqlite3.Error,subprocess.SubprocessError):sys.exit('FALHA: ensaio SFTP QA requer revisao; preserve fixture')
