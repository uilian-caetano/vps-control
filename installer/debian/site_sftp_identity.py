"""Read-only, fail-closed identity binding for the isolated SFTP lifecycle.

A request supplies only a slug plus the inventory fingerprint. The trusted
root adapter obtains the domain, account IDs and public tree independently.
The caller must hold the panel maintenance and account locks for mutations.
"""
import os,re,stat,subprocess
from pathlib import Path
from site_specs import SiteSpec
from site_publication_plan import PublicationTarget
from site_hosting_transaction import require
from site_sftp_registry import validate,change
from site_sftp_plan import ROOT,KEYS,mount_unit
from site_sftp_mount import mountinfo,verify_mount,root_dir,mount_record
from site_removal_quarantine import expected_directory,no_nested_mounts,decode_mount_path
from site_sftp_store import read_registry

STATE=Path('/var/lib/vps-control-sftp')
UNIT_ROOT=Path('/etc/systemd/system')
FP=re.compile(r'[0-9a-f]{64}\Z')


def checked_identity(target,state,record,account):
    require(isinstance(target,PublicationTarget) and state in {'reserved','active'},'site sem conta reservada')
    site=target.site
    require(isinstance(record,dict) and set(record)=={'slug','domain','status','uid','gid'} and record['status']=='active' and record['slug']==site.slug and record['domain']==site.domain,'manifesto de conta divergente')
    uid,gid=record['uid'],record['gid']
    require(type(uid) is int and type(gid) is int and min(uid,gid)>=100 and max(uid,gid)<=2147483647 and account==(uid,gid),'identidade de conta divergente')
    return site,uid,gid


def verify_registered(records,lookup):
    """Revalidate all old identities, never rewrite keys for a reassigned UID."""
    records=validate(records)
    for record in records:
        site,uid,gid=lookup(record['slug'])
        require((site.slug,site.domain,site.local,site.user,uid,gid)==(record['slug'],record['domain'],record['local'],record['user'],record['uid'],record['gid']),'identidade SFTP alterada; revisao necessaria')
    return records


def requested_change(records,target,fingerprint,identity,key,lookup):
    require(isinstance(target,PublicationTarget) and isinstance(fingerprint,str) and FP.fullmatch(fingerprint) and target.fingerprint==fingerprint,'inventario alterado')
    records=verify_registered(records,lookup);site,uid,gid=identity
    require(site==target.site and lookup(site.slug)==identity,'conta alterada durante verificacao')
    return change(records,site,uid,gid,key)


def live_identity(slug):
    """Root-only read: verified inventory, manifest, account and public path."""
    require(os.geteuid()==0,'requer root');SiteSpec(slug,'probe.test',local=True)
    from site_publication_inventory import load
    from provision_site_account import manifest_path,read_manifest,identity,verify
    import grp
    target,state,_=load(slug);site=target.site;record=read_manifest(manifest_path(slug))
    result=checked_identity(target,state,record,identity(site,record));verify(site,record)
    root=Path(site.root);require(root.resolve()==root,'public nao canonico')
    expected_directory(root,result[1],grp.getgrnam('www-data').gr_gid);no_nested_mounts(root,mountinfo())
    name,_=mount_unit(site)
    escaped=subprocess.check_output(['/usr/bin/systemd-escape','--path','--suffix=mount',ROOT+'/'+site.user+'/public'],text=True,timeout=5).strip()
    require(name==escaped,'unidade mount divergente')
    return result


def check_mount(site,*,info=None,root=Path(ROOT)):
    """Existing bind must match public inode and flags, with no nested mount."""
    require(isinstance(site,SiteSpec),'site invalido');root=Path(root);chroot=root/site.user;target=chroot/'public'
    root_dir(root);root_dir(chroot);info=mountinfo() if info is None else info
    result=verify_mount(Path(site.root),target,info)
    # A derived private view is admitted only with exact site identity and
    # sealed manifest; arbitrary sibling paths must never be served.
    require({p.name for p in chroot.iterdir()} in ({'public'},{'public','private'}),'chroot fora do escopo')
    if os.path.lexists(chroot/'private'):
        from site_sftp_private_projection import read_sealed
        _,uid,gid=live_identity(site.slug)
        no_nested_mounts(chroot/'private',info)
        read_sealed(chroot/'private',site=site.slug,uid=uid,gid=gid)
    for line in info.splitlines():
        fields=line.split();require(len(fields)>=10 and '-' in fields,'inventario mounts invalido')
        point=Path(decode_mount_path(fields[4]));require(target not in point.parents,'mount aninhado no chroot')
    return result


def require_revoked(site,*,state=STATE,keys=Path(KEYS),root=Path(ROOT),units=UNIT_ROOT):
    """Site removal may not leave a live key, bind, unit or registry record."""
    require(isinstance(site,SiteSpec),'site invalido');state,keys,root,units=map(Path,(state,keys,root,units))
    if os.path.lexists(state):
        from site_sftp_mixed_store import read_registry as read_mixed
        from site_sftp_password_store import read as read_passwords
        records=read_mixed(state)
        from site_sftp_alias_store import Store
        generation=Store(state,lambda:False).read()
        if generation is not None:
            require(generation["pending"] is None and generation["committed"]["records"]==records,
                    "transação de login SFTP exige revisão")
        require(not any(record['slug']==site.slug for record in records),'SFTP deve ser revogado antes de excluir o site')
        read_passwords(keys.parent,records)  # refuse orphan/drifted password file
    else:require(not os.path.lexists(keys.parent/'passwords'),'credencial SFTP orfa')
    name,_=mount_unit(site)
    require(all(not os.path.lexists(path) for path in (keys/site.user,root/site.user,units/name)), 'recursos SFTP ainda presentes; revogacao obrigatoria')
    return True
