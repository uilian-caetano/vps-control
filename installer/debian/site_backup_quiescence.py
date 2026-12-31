"""Conservative root-only admission for an already reserved, inactive site.

No service stop, DNS alteration, file data reads, backup or account changes.
Live published sites require a separate pause/resume adapter. The eventual
worker must hold hosting/account/update/component locks for the entire proof
and operation. A /proc scan is a point-in-time observation, not a lock.
"""
import os,re
from pathlib import Path
from site_backup_manifest import site_identity
from site_hosting_transaction import require

FP=re.compile(r'[a-f0-9]{64}\Z')

def process_uid(path):
    values=[line.split()[1:] for line in (path/'status').read_text().splitlines() if line.startswith('Uid:')]
    require(len(values)==1 and len(values[0])==4 and all(x.isascii() and x.isdigit() for x in values[0]),
            'UID de processo inconclusivo')
    return tuple(int(x) for x in values[0])

def process_start(path):
    text=(path/'stat').read_text()
    require(text.startswith(path.name+' (') and ') ' in text,'identidade de processo inconclusiva')
    # comm may contain spaces and parentheses; last ")" terminates field 2.
    fields=text.rsplit(') ',1)[1].split()
    require(len(fields)>=20 and fields[19].isdigit(),'tempo de processo inconclusivo')
    return int(fields[19])

def require_only_uid_process(uid,worker=None,*,proc=Path('/proc')):
    require(type(uid) is int and uid>0 and (worker is None or
            (type(worker) is tuple and len(worker)==2 and all(type(x) is int and x>0 for x in worker))),
            'identidade de captura inválida')
    count=0;matched=False
    for entry in proc.iterdir():
        if not entry.name.isascii() or not entry.name.isdigit():continue
        count+=1;require(count<=32768,'inventário de processos extenso')
        try:
            uids=process_uid(entry)
            if uid not in uids:continue
            require(worker is not None and int(entry.name)==worker[0] and uids==(uid,)*4
                    and process_start(entry)==worker[1],'processo adicional ou identidade divergente')
            require(not matched,'processo de captura duplicado')
            matched=True
        except (FileNotFoundError,ProcessLookupError):continue
    if worker is not None:
        require(matched,'processo de captura não comprovado')
        path=Path(proc)/str(worker[0])
        require(process_uid(path)==(uid,)*4 and process_start(path)==worker[1],'processo de captura mudou')
    return True

def reserved_boundary(slug,fingerprint,*,worker=None,scoped_restore=False):
    """Actual host read-only preflight; future root adapter must hold locks."""
    require(os.geteuid()==0 and type(fingerprint) is str and FP.fullmatch(fingerprint),'prova de backup exige root')
    import grp
    from provision_site_account import read_manifest,manifest_path,verify
    from site_publication_inventory import load
    from site_removal import require_no_runtime,optional_runtime_absent
    from site_removal_quarantine import expected_directory,no_nested_mounts
    from site_optional_database_host_inventory import guard_site_removal
    from site_optional_database_inventory import require_unassigned
    target,state,_=load(slug);site=target.site
    require(state=='reserved' and target.fingerprint==fingerprint,'site publicado ou identidade divergente')
    account=read_manifest(manifest_path(slug));verify(site,account)
    require_no_runtime(target);optional_runtime_absent(target)
    guard_site_removal(slug);require_unassigned(slug)
    source=Path(site.root).parent;gid=grp.getgrnam('www-data').gr_gid
    current=expected_directory(source,account['uid'],gid)
    expected_directory(Path(site.root),account['uid'],gid)
    require(source.resolve()==source,'raiz de site não canônica')
    mountinfo=Path('/proc/self/mountinfo').read_text()
    if scoped_restore is True:
        from site_backup_restore_unit import mount_scope
        from site_backup_cgroup import process_member,RESTORE_UNIT
        require(process_member(os.getpid(),unit=RESTORE_UNIT) and mount_scope(mountinfo,slug),
                'mount exato de restauração obrigatório')
        # Dedicated unit owns its own exact site bind; nested mounts are still
        # refused independently. No mount exception in ordinary callers.
        mountinfo='\n'.join(line for line in mountinfo.splitlines() if line.split()[4]!=str(source))
    else:require(scoped_restore is False,'tipo de prova inválido')
    no_nested_mounts(source,mountinfo)
    require_only_uid_process(account['uid'],worker)
    identity=site_identity(site,target.id,target.created_at,account['uid'],runtime=target.runtime)
    result={'site':identity,'fingerprint':target.fingerprint,'source_device':current.st_dev,'source_inode':current.st_ino}
    if not scoped_restore:
        from site_backup_restore_retained import retained
        protected=retained(source,identity)
        if protected:result['retained']=protected
    return result
