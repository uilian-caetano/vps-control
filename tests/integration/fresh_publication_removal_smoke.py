"""Real installed panel inventory, PHP publication and quarantined removal.

Only the DNS answer is synthetic: the runtime, account reservation, publication
transaction, FPM sockets, HTTP host requests, removal CLI and SQLite inventory
commit are real. No external DNS, TLS issuance or real user data is involved.
Runs after a successful fresh disposable installation/restart.
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import pwd
import sqlite3
import stat
import subprocess
import sys
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fresh_install_systemd_smoke import APP,DB,CONFIG,boundary,identity,require,run
SCRIPTS=APP/'installer/debian'
sys.path.insert(0,str(SCRIPTS))
SLUG='retirefixture'
KEEP='keepfixture'
DOMAIN='retirefixture.example.net'
ALIAS='alias-retirefixture.example.net'
KEEP_DOMAIN='keepfixture.example.net'
MARK='synthetic private retirement row'
NEIGHBOR='synthetic neighbor still served'
IPS={'8.8.8.8'}  # fixture configuration only, never contacted.
JOB='a4a39913-5ffa-47e7-936e-dc1577b9b173'
WRONG='a4a39913-5ffa-47e7-936e-dc1577b9b174'

def request(host,path='/'):
    conn=http.client.HTTPConnection('127.0.0.1',80,timeout=3)
    try:
        conn.request('GET',path,headers={'Host':host})
        res=conn.getresponse()
        return res.status,res.read(4096)
    except (OSError,http.client.HTTPException):
        return None,b''
    finally:conn.close()

def wait_page(host,expected,*,absent=False):
    deadline=time.monotonic()+15
    while True:
        status,body=request(host)
        if absent:
            if status!=200 or body!=expected:return
        elif status==200 and body==expected:return
        require(time.monotonic()<deadline,'HTTP fixture não convergiu: '+host)
        time.sleep(.25)

def site_data(site,marker):
    root=Path(site.root).parent
    # Run exactly as the site account. Public PHP reads its own private DB;
    # there is no shared database and the diagnostic marker remains private.
    code="""import os,sqlite3,sys
from pathlib import Path
p=Path(sys.argv[1]);marker=sys.argv[2];os.umask(0o077)
(p/'data').mkdir(mode=0o700);(p/'log').mkdir(mode=0o700)
db=sqlite3.connect(p/'data/application.sqlite3')
db.execute('CREATE TABLE application(text)');db.execute('INSERT INTO application VALUES (?)',(marker,));db.commit();db.close()
(p/'log/application.log').write_text(marker+'\\n')
index=p/'public/index.php'
index.write_text("<?php header('Content-Type: text/plain'); $db=new PDO('sqlite:'.__DIR__.'/../data/application.sqlite3'); echo $db->query('SELECT text FROM application')->fetchColumn();")
index.chmod(0o644)
"""
    run('/usr/sbin/runuser','-u',site.user,'--','/usr/bin/python3','-I','-B','-c',code,str(root),marker)
    return root

def snapshot_tree(root):
    return {str(p.relative_to(root)):(p.stat().st_dev,p.stat().st_ino,p.stat().st_uid,p.stat().st_gid,
            stat.S_IMODE(p.stat().st_mode),hashlib.sha256(p.read_bytes()).hexdigest())
            for p in (root/'public/index.php',root/'data/application.sqlite3',root/'log/application.log')}

def main():
    boundary();os.umask(0o077)
    require((CONFIG/'release.json').is_file() and DB.is_file() and (APP/'BUILD').is_file(),
            'fixture instalada ausente')
    import activate_hosting_site as hosting
    import hosting_runtime as runtime
    import bind_site_inventory as inventory
    from site_publication_inventory import load
    from site_removal_public import expected_dns
    from site_removal_quarantine import QUARANTINE
    from site_specs import SiteSpec
    from provision_site_account import manifest_path,read_manifest
    from site_hosting_tls_transaction import read_record
    with sqlite3.connect(f'file:{DB}?mode=ro',uri=True) as db:
        require(db.execute('SELECT count(*) FROM sites').fetchone()==(0,),'fixture de remoção já possui sites')
    require(not os.path.lexists(runtime.PUBLIC) and not os.path.lexists(QUARANTINE),
            'recursos de publicação já existem')
    before=identity()
    # Enable only the standard HTTP service inside this disposable container;
    # the real runtime adapter prepares the isolated FPM pool and capacity.
    run('/usr/bin/systemctl','unmask','nginx.service')
    run('/usr/bin/systemctl','start','nginx.service')
    runtime.prepare(sorted(IPS))
    code="""import sqlite3,sys,time
db=sqlite3.connect(sys.argv[1]);db.execute('PRAGMA foreign_keys=ON')
with db:
 admin=db.execute('SELECT id FROM administrators').fetchone()[0]
 for slug,domain,aliases in [('retirefixture','retirefixture.example.net',['alias-retirefixture.example.net']),('keepfixture','keepfixture.example.net',[])]:
  now=int(time.time())
  c=db.execute("INSERT INTO sites(slug,primary_domain,php_version,local_only,state,created_by,created_at) VALUES(?,?, '8.4',0,'draft',?,?)",(slug,domain,admin,now))
  for name in [domain]+aliases:db.execute('INSERT INTO site_domains(site_id,domain,created_at) VALUES(?,?,?)',(c.lastrowid,name,now))
 assert db.execute('PRAGMA foreign_key_check').fetchone() is None
db.close()
"""
    run('/usr/sbin/runuser','-u',inventory.PANEL,'--','/usr/bin/python3','-I','-B','-c',code,str(DB))
    target=SiteSpec(SLUG,DOMAIN);neighbor=SiteSpec(KEEP,KEEP_DOMAIN)
    for site in (target,neighbor):inventory.reserve(DB,site.slug)
    source=site_data(target,MARK);other=site_data(neighbor,NEIGHBOR)
    def dns(site,names):
        current,_,_=load(site.slug)
        require(current.site==site and set(current.names)==set(names),'fixture DNS identity changed')
        return expected_dns(current,IPS)
    # No external lookup can be made in the network-none container. All
    # other code paths, actual capacity checks and probes remain untouched.
    with patch.object(hosting,'dns_answers',side_effect=dns):
        for site in (target,neighbor):
            current,state,_=load(site.slug);require(state=='reserved','reserva não comprovada')
            hosting.enable(site.slug,expected_fingerprint=current.fingerprint)
    wait_page(DOMAIN,MARK.encode());wait_page(ALIAS,MARK.encode());wait_page(KEEP_DOMAIN,NEIGHBOR.encode())
    require(request(DOMAIN,'/data/application.sqlite3')[0] in (403,404)
            and request(DOMAIN,'/log/application.log')[0] in (403,404),'arquivo privado servido por HTTP')
    print('OK installed panel inventory and real PHP publication: primary, alias, neighbor and private SQLite/log HTTP denied.',flush=True)
    current,state,_=load(SLUG);other_target,other_state,_=load(KEEP)
    require(state==other_state=='active','publicação não persistiu')
    account=read_manifest(manifest_path(SLUG));other_account=read_manifest(manifest_path(KEEP))
    original=snapshot_tree(source);preserved=snapshot_tree(other)
    source_inode=(source.stat().st_dev,source.stat().st_ino)
    def configs(site):
        name='vps-site-'+site.slug+'.conf'
        return [Path('/etc/nginx/sites-available')/name,Path('/etc/nginx/sites-enabled')/name,Path('/etc/php/8.4/fpm/pool.d')/name]
    neighbor_config=[(p.lstat().st_ino,os.readlink(p) if p.is_symlink() else p.read_bytes()) for p in configs(neighbor)]
    remove=('/usr/bin/python3','-I','-B',str(SCRIPTS/'site_removal.py'),'remove',SLUG,current.fingerprint)
    # Wrong domain must fail before checkpoint, deactivation or quarantine.
    result=run(*remove,WRONG,'--confirm','--domain',KEEP_DOMAIN,ok=False)
    require('"status":"review"' in result and load(SLUG)[1]=='active' and snapshot_tree(source)==original,
            'confirmação de domínio incorreto alterou o site')
    history=hosting.STATE/'removal'/(SLUG+'.json')
    require(not os.path.lexists(history),'recusa criou histórico de remoção')
    wait_page(DOMAIN,MARK.encode())
    # Correct authorization operates only on the synthetic target.
    result=run(*remove,JOB,'--confirm','--domain',DOMAIN,timeout=75)
    require(json.loads(result)=={'status':'done'},'remoção não concluída')
    receipt=read_record(history);destination=Path(receipt['quarantine']['destination'])
    require(receipt['status']=='done' and receipt['runtime']=='disabled' and receipt['renewal']=='none'
            and receipt['dns']=='preserved' and destination==QUARANTINE/(SLUG+'.'+JOB)/'site'
            and not os.path.lexists(source) and (destination.stat().st_dev,destination.stat().st_ino)==source_inode,
            'recibo de quarentena divergente')
    require(snapshot_tree(destination)==original and snapshot_tree(other)==preserved,'conteúdo original ou vizinho alterado')
    require(all(not os.path.lexists(p) for p in configs(target)) and not os.path.lexists(Path(target.socket)),
            'configuração ou socket do site retirado ainda ativo')
    require([(p.lstat().st_ino,os.readlink(p) if p.is_symlink() else p.read_bytes()) for p in configs(neighbor)]==neighbor_config,
            'configuração do site vizinho modificada')
    require(read_manifest(manifest_path(SLUG))=={**account,'status':'retired'}
            and read_manifest(manifest_path(KEEP))==other_account and pwd.getpwnam(target.user).pw_uid==account['uid'],
            'identidade retirada não preservada')
    require(stat.S_IMODE(destination.parent.stat().st_mode)==0o700 and destination.parent.stat().st_uid==0,
            'quarentena não protegida')
    for user in (target.user,neighbor.user,inventory.PANEL):
        run('/usr/sbin/runuser','-u',user,'--','/usr/bin/test','-r',str(destination/'data/application.sqlite3'),ok=False)
    with sqlite3.connect(f'file:{destination}/data/application.sqlite3?mode=ro',uri=True) as db:
        require(db.execute('SELECT text FROM application').fetchall()==[(MARK,)],'linha original não recuperável na quarentena')
    with sqlite3.connect(f'file:{DB}?mode=ro',uri=True) as db:
        require(db.execute('SELECT slug FROM sites').fetchall()==[(KEEP,)]
                and db.execute('SELECT domain FROM site_domains').fetchall()==[(KEEP_DOMAIN,)]
                and db.execute('PRAGMA foreign_key_check').fetchone() is None,'inventário residual/alterado')
    require(load(KEEP)==(other_target,other_state,set()),'identidade do vizinho divergente')
    wait_page(DOMAIN,MARK.encode(),absent=True);wait_page(ALIAS,MARK.encode(),absent=True);wait_page(KEEP_DOMAIN,NEIGHBOR.encode())
    require(identity()==before,'identidade administrativa, chaves ou release alteradas')
    print('OK exact installed PHP site removal: wrong domain refused, alias/pool/socket retired, SQLite/log and original inode quarantined, neighbor/admin preserved; recovery bytes readable only by root.',flush=True)
    # Existing application extensions are not interchangeable. The installed
    # inspector must use exact names, with bare names still meaning .sqlite3.
    code="""import os,sqlite3,sys
from pathlib import Path
p=Path(sys.argv[1]);os.umask(0o077)
for suffix in ('db','sqlite'):
 db=sqlite3.connect(p/('application.'+suffix))
 db.execute('CREATE TABLE application(text)')
 db.execute('INSERT INTO application VALUES (?)',('synthetic '+suffix,));db.commit();db.close()
(p/'not-sqlite.db').write_text('not SQLite')
"""
    run('/usr/sbin/runuser','-u',neighbor.user,'--','/usr/bin/python3','-I','-B','-c',code,str(other/'data'))
    query=('/usr/bin/python3','-I','-B',str(SCRIPTS/'site_sqlite.py'),KEEP)
    rows=json.loads(run(*query,'list'))
    require([r['name'] for r in rows]==['application','application.db','application.sqlite'],'catálogo SQLite divergente')
    for name,marker,suffix in [('application',NEIGHBOR,'sqlite3'),('application.db','synthetic db','db'),
                               ('application.sqlite','synthetic sqlite','sqlite'),('application.sqlite3',NEIGHBOR,'sqlite3')]:
        path=other/('data/application.'+suffix);before=hashlib.sha256(path.read_bytes()).hexdigest()
        require(json.loads(run(*query,'tables','--name',name))==['application'],'tabela SQLite indisponível')
        require(json.loads(run(*query,'rows','--name',name,'--table','application'))['rows']==[[marker]],'consulta SQLite divergente')
        require(hashlib.sha256(path.read_bytes()).hexdigest()==before,'consulta alterou banco')
    run(*query,'create','--name','new.db','--confirm',ok=False)
    require(not (other/'data/new.db').exists() and not (other/'data/new.db.sqlite3').exists(),'criação não homologada executada')
    print('OK installed site-UID SQLite inspector: exact .db/.sqlite/.sqlite3, legacy stem, read-only and invalid mutations refused.',flush=True)

if __name__=='__main__':main()
