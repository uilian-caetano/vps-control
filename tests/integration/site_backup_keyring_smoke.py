"""Disposable Debian test: root-held key opened through FD to distinct UID."""
import os,pwd,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_keyring import Keyring,cipher_account,CIPHER,generation
from site_hosting_transaction import require

ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent'}
def smoke(site_user):
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VPS_CONTROL_CI_DISPOSABLE')=='1'
            and os.geteuid()==0 and Path('/.dockerenv').exists()
            and Path('/proc/1/comm').read_text().strip()!='systemd','disposable fixture required')
    site=pwd.getpwnam(site_user)
    try:pwd.getpwnam(CIPHER)
    except KeyError:pass
    else:raise RuntimeError('cipher fixture identity already exists')
    subprocess.run(['/usr/sbin/useradd','--system','--user-group','--no-create-home','--shell','/usr/sbin/nologin',CIPHER],
                   check=True,timeout=15,env=ENV)
    try:
        identity={'slug':'keyproof','domain':'keyproof.test','site_id':1,'created_at':1,'uid':site.pw_uid,'runtime':'php'}
        uid,gid=cipher_account(identity)
        with tempfile.TemporaryDirectory(prefix='cdns-key-proof-',dir='/run') as name:
            root=Path(name);ring=Keyring(root,0);keyid=ring.create(identity,confirmed=True)
            # Neither site nor cipher account can reopen the root key file.
            path=root/(generation(identity)+'.key')
            for user,group in ((site.pw_uid,site.pw_gid),(uid,gid)):
                result=subprocess.run(['/usr/bin/test','-r',str(path)],user=user,group=group,extra_groups=[],
                                      env=ENV,timeout=5)
                require(result.returncode==1,'key path accessible to unprivileged UID')
            # A trusted fixed wrapper maps the inherited read-only FD to 3.
            # No key bytes in argv/environment, no key output.
            wrapper='import os,sys;fd=int(sys.argv[1]);os.dup2(fd,3,inheritable=True);os.close(fd) if fd!=3 else None;os.execv(sys.argv[2],sys.argv[2:])'
            cli=str(Path(__file__).resolve().parents[2]/'src/bin/site-backup-cipher.php')
            def call(mode,data):
                fd=ring.open_verified(identity,keyid)
                try:
                    r=subprocess.run(['/usr/bin/python3','-I','-B','-c',wrapper,str(fd),'/usr/bin/php8.4',cli,mode,'a'*64],
                                     input=data,capture_output=True,user=uid,group=gid,extra_groups=[],pass_fds=(fd,),
                                     env=ENV,timeout=15)
                    require(r.returncode==0 and not r.stderr,'cipher FD operation failed')
                    return r.stdout
                finally:os.close(fd)
            payload=b'private disposable key proof'
            ciphertext=call('encrypt',payload)
            require(ciphertext!=payload and payload not in ciphertext,'ciphertext invalid')
            require(call('verify',ciphertext)==b'','verify emitted plaintext')
            require(call('decode-stage',ciphertext)==payload,'decoded fixture differs')
            print('OK separate cipher UID inherits only root-verified key FD; site and cipher path denied.',flush=True)
    finally:
        subprocess.run(['/usr/sbin/userdel',CIPHER],check=True,timeout=15,env=ENV)
