"""Inert SFTP authentication-mode candidates. No account/PAM/daemon changes.

Dedicated PAM password service is separate from UNIX account authentication;
the existing key-only projection remains byte-identical until selected.
Password hashes are never placed in sshd_config or public status.
"""
import re
from site_specs import SiteSpec
from site_sftp_plan import daemon_config,ROOT,KEYS,HOSTKEY
from site_hosting_transaction import require

PAM_SERVICE='vps-control-sftp-password'
PAM_PATH='/etc/pam.d/'+PAM_SERVICE
PASSWORD_FILE='/etc/vps-control-sftp/passwords'
BCRYPT=re.compile(r'\$2y\$12\$[./A-Za-z0-9]{53}\Z')


def choices(entries):
    require(isinstance(entries,list) and 1<=len(entries)<=100,'inventario SFTP invalido')
    users={}
    for entry in entries:
        require(isinstance(entry,tuple) and len(entry)==2 and isinstance(entry[0],SiteSpec)
                and isinstance(entry[1],str) and entry[1] in {'key','password'},'metodo SFTP invalido')
        site,method=entry
        require(site.user not in users,'usuario SFTP duplicado');users[site.user]=(site,method)
    return users


def config(entries):
    users=choices(entries);base=daemon_config([site for site,_ in users.values()])
    selected=sorted(user for user,(_,method) in users.items() if method=='password')
    if not selected:return base
    # Globally deny passwords. Only canonical individually selected users
    # receive password-only authentication and the separate PAM auth stack.
    return (base+'PerSourceMaxStartups 3\nPerSourcePenalties authfail:5s min:15s max:120s\n'
            'Match User '+','.join(selected)+'\n'
            '    PasswordAuthentication yes\n'
            '    PubkeyAuthentication no\n'
            '    KbdInteractiveAuthentication no\n'
            '    AuthenticationMethods password\n'
            '    PAMServiceName '+PAM_SERVICE+'\n'
            '    PermitEmptyPasswords no\n')


def pam_config():
    """Candidate only; bind to actual package and verify account policy first."""
    return ('# VPS Control dedicated SFTP-only password authentication\n'
            'auth optional pam_faildelay.so delay=2000000\n'
            'auth required pam_pwdfile.so pwdfile='+PASSWORD_FILE+'\n'
            'account include sshd\n'
            'session include sshd\n'
            'password required pam_deny.so\n')


def password_hash(value):
    # PHP password_hash(PASSWORD_BCRYPT, cost=12) emits this exact format.
    # The user password is never accepted by this root projection.
    require(isinstance(value,str) and BCRYPT.fullmatch(value),'hash SFTP invalido')
    return value


def password_file(entries,hashes):
    users=choices(entries);selected={user for user,(_,m) in users.items() if m=='password'}
    require(isinstance(hashes,dict) and set(hashes)==selected,'inventario de senhas divergente')
    return ''.join(user+':'+password_hash(hashes[user])+'\n' for user in sorted(selected))


def effective(output,entries,user,*,hostkey=HOSTKEY):
    """Validate actual per-user sshd -T -C output, including all restrictions."""
    users=choices(entries);require(user in users,'usuario nao autorizado')
    fields={}
    for line in output.splitlines():
        if not line.strip():continue
        pieces=line.split(None,1);require(len(pieces)==2,'saida sshd invalida')
        key,value=pieces[0],' '.join(pieces[1].split());fields.setdefault(key,[]).append(value)
    password=users[user][1]=='password'
    expected={'port':'2222','listenaddress':'127.0.0.1:2222','hostkey':hostkey,
              'permitrootlogin':'no','passwordauthentication':'yes' if password else 'no',
              'pubkeyauthentication':'no' if password else 'yes','authenticationmethods':'password' if password else 'publickey',
              'kbdinteractiveauthentication':'no','pamservicename':PAM_SERVICE if password else 'sshd',
              'permittty':'no','disableforwarding':'yes','allowtcpforwarding':'no','allowagentforwarding':'no',
              'x11forwarding':'no','permittunnel':'no','usepam':'yes','permitemptypasswords':'no',
              'permituserenvironment':'no','permituserrc':'no','strictmodes':'yes','pubkeyacceptedalgorithms':'ssh-ed25519','maxauthtries':'3',
              'maxsessions':'1','authorizedkeysfile':KEYS+'/%u','chrootdirectory':ROOT+'/%u',
              'forcecommand':'internal-sftp -d /public -u 0022 -P symlink,hardlink','subsystem':'sftp internal-sftp'}
    if any(m=='password' for _,m in users.values()):
        expected.update(persourcemaxstartups='3',persourcepenaltyexemptlist='none',logingracetime='30',maxstartups='3:30:10')
        penalty=fields.get('persourcepenalties',[])
        require(len(penalty)==1 and {'authfail:5','min:15','max:120'}<=set(penalty[0].split()),'penalidades SFTP divergentes')
    for key,value in expected.items():require(fields.get(key)==[value],'politica SFTP divergente: '+key)
    require(sorted(fields.get('allowusers',[]))==sorted(users),'usuarios SFTP divergentes')
    return True
