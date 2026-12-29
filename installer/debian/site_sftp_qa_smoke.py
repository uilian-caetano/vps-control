"""Explicit disposable two-account QA end-to-end test, never production.

Uses its own SQLite fixture, not the panel inventory. Real test accounts have
unique .test identities; uploaded fixture files are quarantined and UIDs
retired. No external ports, DNS, administrative SSH or existing site data.
Run only from a reviewed installed QA build with root operator confirmation.
"""
import argparse,fcntl,grp,json,os,pwd,secrets,sqlite3,stat,subprocess,sys,tempfile,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind_site_inventory as inventory
import provision_site_account as accounts
from site_specs import SiteSpec
from site_publication_inventory import load
from site_sftp_identity import STATE,require_revoked
from site_sftp_store import read_registry
from site_sftp_lifecycle import mutate,Runtime,histories
from site_sftp_sshd import verify_hostkey,HOST
from site_removal_quarantine import quarantine
from site_hosting_transaction import require,directory,journal,sync_directory
from activate_hosting_site import LOCK

APP=Path('/opt/vps-control-panel')
REPORTS=Path('/var/lib/vps-control-sftp-smoke')


def job():return str(uuid.uuid4())


def preflight(confirm):
    require(confirm is True and os.geteuid()==0 and Path(__file__).resolve().parent==APP/'installer/debian','ensaio exige release QA instalada e confirmacao root')
    require(Path('/proc/1/comm').read_text().strip()=='systemd','systemd obrigatorio')
    auto=Path('/var/lib/vps-control-qa-updater/auto.json');info=auto.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o640 and info.st_size<=4096,'estado QA invalido')
    value=json.loads(auto.read_text());require(value.get('status')=='waiting' and value.get('enabled') is True and type(value.get('next_check')) is int and value['next_check']>=int(time.time())+180,'aguarde proxima atualizacao QA antes do ensaio')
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


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm-qa',action='store_true');a=p.parse_args()
    try:execute(a.confirm_qa)
    except (OSError,RuntimeError,ValueError,sqlite3.Error,subprocess.SubprocessError):sys.exit('FALHA: ensaio SFTP QA requer revisao; preserve fixture')
