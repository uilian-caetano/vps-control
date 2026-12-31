"""Interactive installed core in a disposable network-none Debian container.

APT base dependencies are preloaded in the image. This proves actual package
setup, agent/units, TTY admin bootstrap, HTTPS and persistence, not APT
installation on a clean provider VM. Never run on a VPS, even a test VPS.
"""
import errno
import hashlib
import json
import os
import pathlib
import pty
import secrets
import select
import signal
import sqlite3
import stat
import subprocess
import sys
import tarfile
import time

Path=pathlib.Path
PACKAGE=Path('/var/backups/cdns-fresh-install-fixture/package')
BUNDLE=Path('/bundle')
APP=Path('/opt/vps-control-panel')
CONFIG=Path('/etc/vps-control-panel')
DB=Path('/var/lib/vps-control-panel/panel.sqlite3')
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8','HOME':'/root'}

def require(ok,message):
    if not ok:raise RuntimeError(message)

def boundary():
    require(os.environ.get('VPS_CONTROL_CI_DISPOSABLE')=='1' and os.geteuid()==0
            and Path('/.dockerenv').is_file() and Path('/proc/1/comm').read_text().strip()=='systemd'
            and {p.name for p in Path('/sys/class/net').iterdir()}=={'lo'},'somente container descartável sem rede')

def run(*argv,timeout=60,ok=True):
    proc=subprocess.run(argv,env=ENV,text=True,capture_output=True,timeout=timeout)
    require((proc.returncode==0)==ok,'comando inesperado: '+Path(argv[0]).name+' '+str(proc.returncode)+' '+proc.stdout[-400:]+proc.stderr[-700:])
    return proc.stdout

def extract():
    require(not os.path.lexists(PACKAGE.parent),'fixture já existe')
    archives=list(BUNDLE.glob('vps-control-*.tar.gz'))
    require(len(archives)==1,'pacote ambíguo')
    archive=archives[0]
    checksum=archive.with_name(archive.name+'.sha256')
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    require(checksum.read_text()==digest+'  '+archive.name+'\n','checksum do pacote divergente')
    PACKAGE.parent.mkdir(mode=0o700);PACKAGE.mkdir(mode=0o700)
    with tarfile.open(archive,'r:gz') as tar:tar.extractall(PACKAGE,filter='data')
    require((PACKAGE/'REVISION').read_text().strip()==os.environ.get('CDNS_FIXTURE_REVISION'),
            'revisão do pacote divergente')
    require((PACKAGE/'vendor/autoload.php').is_file(),'pacote incompleto')
    require(not any(p.is_symlink() for p in PACKAGE.rglob('*')),'pacote contém links')

def credential_probe():
    # Reproduce LoadCredential under the same service restrictions without
    # touching the application's real key, before any CDNS accounts exist.
    require(run('/usr/bin/findmnt','-n','-o','PROPAGATION','--target','/run').strip()=='shared',
            'tmpfs /run da fixture não propaga mounts de credenciais')
    source=PACKAGE.parent/'credential-probe.key'
    source.write_bytes(b'Q'*32);source.chmod(0o600)
    code="""import os,stat,pathlib
p=pathlib.Path(os.environ.get('CREDENTIALS_DIRECTORY',''))
assert str(p)=='/run/credentials/cdns-install-credential-probe.service'
for q in [p,p/'probe.key']:
 try:
  i=q.lstat();print('credential metadata',q.name,i.st_uid,oct(stat.S_IMODE(i.st_mode)),flush=True)
 except OSError as e:
  print('credential unreachable',q.name,e.errno,flush=True);raise
assert p.is_dir() and not p.is_symlink() and (p.stat().st_mode&0o777) in (0o500,0o550)
f=p/'probe.key'
assert f.is_file() and not f.is_symlink() and f.stat().st_nlink==1 and (f.stat().st_mode&0o777) in (0o400,0o440)
assert f.read_bytes()==b'Q'*32
assert not os.access('/var/backups/cdns-fresh-install-fixture/credential-probe.key',os.R_OK)
"""
    try:
        out=run('/usr/bin/systemd-run','--unit=cdns-install-credential-probe.service','--wait','--pipe','--collect',
                '--property=User=nobody','--property=Group=nogroup','--property=UMask=0077',
                '--property=LoadCredential=probe.key:'+str(source),'--property=NoNewPrivileges=yes',
                '--property=PrivateDevices=yes','--property=PrivateTmp=yes','--property=ProtectHome=yes',
                '--property=ProtectSystem=strict','--property=RestrictAddressFamilies=AF_UNIX',
                '--property=CapabilityBoundingSet=','/usr/bin/python3','-I','-B','-c',code,timeout=30)
        print(out,flush=True)
        print('OK fixture actual systemd private LoadCredential readable only through service mount.',flush=True)
    finally:source.unlink()


def interactive_setup():
    password=secrets.token_urlsafe(24).encode()
    prompts=[(b'digite PREPARAR para continuar:',b'PREPARAR'),
             (b'0 Sair',b'2'),
             (b'digite INSTALAR para confirmar:',b'INSTALAR'),
             (b'Senha do primeiro administrador:',password),
             (b'Confirme a senha:',password)]
    pid,fd=pty.fork()
    if pid==0:
        os.execve('/bin/bash',['/bin/bash',str(PACKAGE/'install.sh'),'--setup'],ENV)
    transcript=bytearray();cursor=0;deadline=time.monotonic()+240;exited=False
    try:
        while time.monotonic()<deadline:
            ready,_,_=select.select([fd],[],[],0.5)
            if not ready:continue
            try:chunk=os.read(fd,8192)
            except OSError as error:
                if error.errno!=errno.EIO:raise
                break
            if not chunk:break
            transcript.extend(chunk)
            require(len(transcript)<=1024*1024,'transcrição excedeu limite')
            while prompts:
                marker,response=prompts[0]
                pos=transcript.find(marker,cursor)
                if pos<0:break
                cursor=pos+len(marker);prompts.pop(0)
                # Existing interactive-password smoke follows the same PTY wait.
                time.sleep(.15)
                os.write(fd,response+b'\n')
        else:raise RuntimeError('timeout do setup')
        _,status=os.waitpid(pid,0);exited=True
        require(os.waitstatus_to_exitcode(status)==0 and not prompts,
                'setup falhou: '+transcript.replace(password,b'[redacted]').decode(errors='replace')[-3500:])
        require(password not in transcript,'senha sintética apareceu na transcrição')
        print('OK package --setup PTY: base with preloaded packages, essential profile and unique administrator.',flush=True)
    finally:
        os.close(fd)
        if not exited:
            try:os.killpg(pid,signal.SIGKILL)
            except ProcessLookupError:pass
            os.waitpid(pid,0)

def identity():
    manifest=json.loads((CONFIG/'release.json').read_text())
    # Read metadata only; never print the synthetic password, hash or keys.
    with sqlite3.connect(f'file:{DB}?mode=ro',uri=True) as db:
        require(db.execute('PRAGMA quick_check').fetchone()==('ok',),'SQLite incoerente')
        require(db.execute('SELECT username, substr(password_hash,1,10) FROM administrators').fetchall()==[('admin-vps','$argon2id$')],
                'identidade administrativa divergente')
        require(db.execute('SELECT COUNT(*) FROM administrator_bootstrap').fetchone()==(1,),'bootstrap duplicado')
    for name in (CONFIG/'backup.key',CONFIG/'mfa/mfa.key'):
        i=name.lstat();require(stat.S_ISREG(i.st_mode) and i.st_nlink==1 and not i.st_mode&0o077,'chave sem proteção')
    return {'build':(APP/'BUILD').read_text().strip(),'manifest':manifest,
            'key_ids':[(name.stat().st_dev,name.stat().st_ino,name.stat().st_mode,name.stat().st_mtime_ns)
                       for name in (CONFIG/'backup.key',CONFIG/'mfa/mfa.key')],
            'db_id':(DB.stat().st_dev,DB.stat().st_ino)}

def verify():
    # The real product doctor independently verifies agent and HTTPS/TLS.
    require('RESULTADO: painel HTTPS em loopback e timer ativos.' in run('/bin/bash',str(PACKAGE/'install.sh'),'--doctor',timeout=90),
            'doctor não comprovado')
    require('Instalação gerenciada detectada.' in run('/bin/bash',str(PACKAGE/'install.sh'),'--qa-status'),'classificação divergente')
    require(run('/usr/bin/systemctl','is-active','vps-control-agent.socket').strip()=='active','socket inativo')
    for unit in ('nginx.service','php8.4-fpm.service','ssh.service'):
        require(run('/usr/bin/systemctl','show','-p','LoadState','--value',unit).strip()=='masked','unidade padrão não mascarada')
    listeners=run('/usr/bin/ss','-H','-ltn').splitlines()
    require(all(row.split()[3].startswith(('127.0.0.1:','[::1]:')) for row in listeners),'listener não local')
    require(any(row.split()[3]=='127.0.0.1:18443' for row in listeners),'listener do painel ausente')
    require(not any(row.split()[3].endswith((':2222',':8443')) for row in listeners),'SFTP ou painel público indevido')
    print('OK real systemd agent, HTTPS loopback, protected admin/keys and no public/SFTP listener.',flush=True)

def setup():
    require(not APP.exists() and not CONFIG.exists() and not DB.exists(),'host já instalado')
    extract()
    require('Sem caminhos conhecidos de instalação.' in run('/bin/bash',str(PACKAGE/'install.sh'),'--qa-status'),'host não limpo')
    credential_probe()
    interactive_setup()
    verify()
    before=identity()
    require(before['build']==(PACKAGE/'BUILD').read_text().strip(),'build instalada divergente')
    # Fresh setup must reject the existing state. Use PTY (empty input); no
    # confirmation is ever provided, no APT or mutation is authorized here.
    result=run('/usr/bin/script','-q','-e','-c','/bin/bash '+str(PACKAGE/'install.sh')+' --setup','/dev/null',ok=False)
    require('vestígio de hospedagem detectado' in result and 'Plano APT' not in result,'setup existente não recusado antes de APT')
    require(identity()==before,'instalação existente alterada ao recusar setup')
    (PACKAGE.parent/'receipt.json').write_text(json.dumps(before,sort_keys=True))
    print('OK repeat --setup refused; manifest, SQLite identity and private keys preserved.',flush=True)

def after_restart():
    verify()
    saved=json.loads((PACKAGE.parent/'receipt.json').read_text())
    require(json.loads(json.dumps(identity()))==saved,'estado persistente divergente após reboot descartável')
    print('OK reboot fixture: same build, manifest, administrator, DB and key identities; all services accessible.',flush=True)

if __name__=='__main__':
    boundary()
    os.umask(0o077)
    require(len(sys.argv)==2 and sys.argv[1] in ('setup','after-restart'),'ação inválida')
    {'setup':setup,'after-restart':after_restart}[sys.argv[1]]()
