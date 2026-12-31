"""Dedicated host-key and effective OpenSSH policy verification.

No login shell, no public bind, no modification of administrative sshd.
Host-key generation is explicitly root-only at the fixed managed path. The
syntax-only check also works against synthetic configurations in CI.
"""
import os,stat,subprocess,tempfile
from pathlib import Path
from site_hosting_transaction import require,create,sync_directory
from site_sftp_files import secure_dir,owner_group
from site_sftp_plan import public_key,ROOT,KEYS,HOSTKEY
from site_sftp_registry import validate,render
from site_sftp_store import read_bytes

HOST=Path(HOSTKEY)
SSHD='/usr/sbin/sshd'
KEYGEN='/usr/bin/ssh-keygen'


def run(*args):
    return subprocess.run(args,check=True,timeout=12,capture_output=True,text=True,env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'})


def verify_hostkey(path):
    path=Path(path);pub=path.with_suffix('.pub');secure_dir(path.parent)
    info=path.lstat();require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_gid==owner_group() and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600 and 0<info.st_size<=8192,'host key insegura')
    info=pub.lstat();require(info.st_gid==owner_group(),'host key publica insegura')
    value=public_key(read_bytes(pub,0o644,1024).decode('ascii').rstrip('\n'))
    observed=public_key(run(KEYGEN,'-y','-f',str(path)).stdout.rstrip('\n'))
    require(value==observed,'host key publica nao corresponde')
    return value


def prepare_hostkey(*,confirm=False):
    require(confirm is True and os.geteuid()==0,'host key dedicada exige root e confirmacao')
    return generate_hostkey(HOST)


def generate_hostkey(path):
    """Generate only in a trusted directory. Existing keys are never replaced.

    Root adapter exposes only the fixed HOST; tests use a synthetic directory.
    """
    path=Path(path);pub=path.with_suffix('.pub');secure_dir(path.parent)
    if os.path.lexists(path) or os.path.lexists(pub):return verify_hostkey(path)
    with tempfile.TemporaryDirectory(prefix='.host-',dir=path.parent) as folder:
        candidate=Path(folder)/'key';run(KEYGEN,'-q','-t','ed25519','-N','','-f',str(candidate))
        data=read_bytes(candidate,0o600,8192);public=public_key(candidate.with_suffix('.pub').read_text().rstrip('\n')).encode('ascii')
        created=[]
        try:
            for target,body,mode in ((path,data,0o600),(pub,public,0o644)):
                create(target,body,mode);created.append((target,body,mode));os.chown(target,os.geteuid(),owner_group())
            sync_directory(path.parent);return verify_hostkey(path)
        except BaseException:
            for target,body,mode in reversed(created):
                require(read_bytes(target,mode,len(body))==body,'host key parcial requer revisao');target.unlink()
            sync_directory(path.parent);raise


def effective_policy(output,records,*,hostkey=HOSTKEY):
    records=validate(records);require(bool(records),'inventario SFTP vazio')
    fields={}
    for line in output.splitlines():
        if not line.strip():continue
        pieces=line.split(None,1);require(len(pieces)==2,'saida sshd invalida')
        key,value=pieces[0],' '.join(pieces[1].split());fields.setdefault(key,[]).append(value)
    expected={'port':'2222','listenaddress':'127.0.0.1:2222','hostkey':hostkey,
              'permitrootlogin':'no','passwordauthentication':'no','kbdinteractiveauthentication':'no','pubkeyauthentication':'yes','authenticationmethods':'publickey','strictmodes':'yes','usepam':'yes','permitemptypasswords':'no','permituserenvironment':'no','permituserrc':'no','disableforwarding':'yes','allowtcpforwarding':'no','allowagentforwarding':'no','x11forwarding':'no','permittunnel':'no','permittty':'no','pubkeyacceptedalgorithms':'ssh-ed25519','authorizedkeysfile':KEYS+'/%u','chrootdirectory':ROOT+'/%u','forcecommand':'internal-sftp -d /public -u 0022 -P symlink,hardlink','subsystem':'sftp internal-sftp'}
    for key,value in expected.items():require(fields.get(key)==[value],'politica sshd divergente: '+key)
    require(sorted(fields.get('allowusers',[]))==sorted(r['user'] for r in records),'usuarios sshd divergentes')
    return True


def verify_candidate(staged,records):
    """Strict syntactic validation and effective no-listener policy (-G)."""
    records=validate(records);staged=Path(staged)
    if not records:return not os.path.lexists(staged/'sshd_config')
    expected=render(records)['config'].encode('ascii');config=staged/'sshd_config'
    require(read_bytes(config,0o600,len(expected))==expected,'candidato sshd divergente')
    return effective_policy(run(SSHD,'-G','-f',str(config)).stdout,records)


def verify_live(records):
    """Root adapter calls after projection and host-key generation, before start."""
    require(os.geteuid()==0,'requer root');records=validate(records);require(bool(records),'inventario vazio')
    verify_hostkey(HOST);config=HOST.parent/'sshd_config';expected=render(records)['config'].encode('ascii');require(read_bytes(config,0o600,len(expected))==expected,'configuracao sshd divergente')
    run(SSHD,'-t','-f',str(config))
    for record in records:
        output=run(SSHD,'-T','-f',str(config),'-C','user='+record['user']+',host=localhost,addr=127.0.0.1').stdout
        effective_policy(output,records)
    return True
