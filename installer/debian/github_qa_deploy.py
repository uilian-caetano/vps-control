"""QA code-only update transaction from one verified GitHub Actions artifact.

Called by the independent updater, not a service stopped during panel update.
No database migration or automatic DB restoration; preserve current data.
"""
import contextlib,importlib.util,fcntl,hashlib,io,json,os,sqlite3,stat,subprocess,sys,tarfile
from pathlib import Path
from site_hosting_transaction import create,directory,journal,require,sync_directory
from github_qa_policy import SHA,BUILD,LIMIT,digest
from github_qa_client import GithubQA
from github_qa_credential import read_token

APP=Path("/opt/vps-control-panel")
DB=Path("/var/lib/vps-control-panel/panel.sqlite3")
LOCK=Path("/run/lock/vps-control-panel-dev.lock")
QUEUE=Path("/var/lib/vps-control-agent-jobs")
AGENT=Path("/opt/vps-control/agent/server.py")


def stage_package(approved,archive,jobdir,previous):
    directory(jobdir,private=True)
    build=archive["build"];payload=archive["tar"]
    require(isinstance(previous,str) and BUILD.fullmatch(previous) and BUILD.fullmatch(build) and int(build)>int(previous),"build nao e posterior")
    require(digest(payload)==archive["tar_sha256"] and SHA.fullmatch(approved["sha"]),"artefato divergente")
    path=jobdir/("vps-control-"+build+".tar.gz");create(path,payload,0o600)
    package=jobdir/"package";package.mkdir(mode=0o700)
    # The archive already passed bounded canonical-path validation in GithubQA.download.
    with tarfile.open(fileobj=io.BytesIO(payload),mode="r:gz") as tar:tar.extractall(package,filter="data")
    package.chmod(0o700);directory(package,private=True)
    require((package/"REVISION").read_text().strip()==approved["sha"] and (package/"BUILD").read_text().strip()==build,"pacote extraido diverge")
    sync_directory(jobdir);return package


def file_sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def credentials_metadata():
    base=Path("/etc/vps-control-panel")
    names=("cloudflare.json","cloudflare.token","cloudflare-ingress.key.pem","cloudflare-ingress.pub.pem",
           "github-qa-read.token","github-qa-ingress.key.pem","github-qa-ingress.pub.pem")
    items={}
    for name in names:
        path=base/name
        if os.path.lexists(path):
            i=path.lstat();require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1,"credencial insegura")
            items[name]=(i.st_dev,i.st_ino,i.st_mode,i.st_size,i.st_mtime_ns)
    zones=base/"cloudflare-zones"
    if zones.exists():
        directory(zones,private=True)
        for folder in zones.iterdir():
            directory(folder,private=True)
            for name in ("config.json","token"):
                path=folder/name;i=path.lstat();require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and stat.S_IMODE(i.st_mode)==0o600,"credencial de zona insegura")
                items[str(path)]=(i.st_dev,i.st_ino,i.st_mode,i.st_size,i.st_mtime_ns)
    return items


def runtime_metadata():
    paths=sorted(Path("/etc/nginx/sites-available").glob("vps-site-*.conf"))+sorted(Path("/etc/php/8.4/fpm/pool.d").glob("vps-site-*.conf"))
    result={str(p):file_sha(p) for p in paths}
    for path in Path("/etc/nginx/sites-enabled").glob("vps-site-*.conf"):
        require(path.is_symlink(),"configuracao externa");result[str(path)]=os.readlink(path)
    return result


def backup_database(jobdir):
    info=DB.lstat();require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and not info.st_mode&0o007,"SQLite inseguro")
    target=jobdir/"panel.sqlite3";require(not os.path.lexists(target),"backup ocupado")
    with sqlite3.connect("file:"+str(DB)+"?mode=ro",uri=True,timeout=5) as source,sqlite3.connect(target) as dest:
        source.backup(dest);require(dest.execute("PRAGMA integrity_check").fetchone()==("ok",),"backup divergente")
    target.chmod(0o600);sync_directory(jobdir)
    return file_sha(target)


def pending_jobs(*,include_external=True):
    from site_sftp_external_block import busy as external_busy
    if include_external and external_busy():return True
    from site_backup_active_request import pending as active_backup_pending
    from site_log_migration import pending as log_pending
    if active_backup_pending() or log_pending():return True
    directory(QUEUE.parent)
    return any(QUEUE.glob("*.hosting-request")) or any(QUEUE.glob("*.data-request")) or any(QUEUE.glob("*.component-request")) or any(QUEUE.glob("*.sftp-request")) or any(QUEUE.glob("*.request"))


def checked_prepared(sha,prepared):
    """Internal same-process package; metadata was rechecked before begin.
    Never accepted from the agent protocol or a file supplied by the panel.
    """
    require(type(prepared) is tuple and len(prepared)==2,"pacote preparado invalido")
    approved,archive=prepared
    require(type(approved) is dict and set(approved)=={"id","digest","size","sha","run"}
            and approved["sha"]==sha and SHA.fullmatch(sha)
            and type(approved["id"]) is int and approved["id"]>0
            and type(approved["run"]) is int and approved["run"]>0
            and type(approved["size"]) is int and 0<approved["size"]<=LIMIT
            and isinstance(approved["digest"],str) and len(approved["digest"])==64
            and all(c in "0123456789abcdef" for c in approved["digest"]),"recibo de artefato divergente")
    require(type(archive) is dict and set(archive)=={"build","tar","tar_sha256"}
            and isinstance(archive["build"],str) and BUILD.fullmatch(archive["build"])
            and type(archive["tar"]) is bytes and 0<len(archive["tar"])<=LIMIT
            and archive["tar_sha256"]==digest(archive["tar"]),"pacote preparado divergente")
    return approved,archive


CANDIDATE_MODULES=("panel_release","install_panel_dev","prepare_agent","manage_agent","cloudflare_ingress")


@contextlib.contextmanager
def candidate_modules(package):
    """Execute exact staged sources, not a previously cached active module.

    The one-shot updater imports release_compatibility before deploy, which
    can pre-cache the ACTIVE panel_release. sys.path alone does not select
    the candidate. Keep the scope fixed, restore original references, and
    never execute caller-supplied Python paths or arbitrary module names.
    """
    package=Path(package)
    base=package/"installer/debian"
    require(package.is_absolute() and base.resolve()==base,"origem candidata divergente")
    for folder in (package,package/"installer",base):
        directory(folder)
    saved={name:sys.modules.get(name) for name in CANDIDATE_MODULES}
    paths=list(sys.path);loaded={}
    try:
        sys.path.insert(0,str(base))
        for name in CANDIDATE_MODULES:
            path=base/(name+".py");info=path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid()
                    and info.st_nlink==1 and not info.st_mode&0o022 and 0<info.st_size<=1024*1024,
                    "modulo candidato inseguro")
            spec=importlib.util.spec_from_file_location(name,path)
            require(spec is not None and spec.loader is not None,"modulo candidato inconclusivo")
            module=importlib.util.module_from_spec(spec)
            # Source is bounded root-owned code already verified as the exact
            # CI artifact; compile the file bytes without using pycache.
            sys.modules[name]=module
            raw=path.read_bytes()
            require(len(raw)==info.st_size,"modulo candidato mudou")
            exec(compile(raw,str(path),"exec"),module.__dict__)
            require(Path(module.__file__).resolve()==path,"origem candidata divergente")
            loaded[name]=module
        require(loaded["install_panel_dev"].SOURCE==package and loaded["manage_agent"].REPO==package,
                "origem da instalacao candidata divergente")
        yield loaded["panel_release"],loaded["install_panel_dev"],loaded["manage_agent"]
    finally:
        sys.path[:]=paths
        for name,module in saved.items():
            if module is None:sys.modules.pop(name,None)
            else:sys.modules[name]=module


def deploy(sha,jobdir,*,prepared=None):
    require(os.geteuid()==0 and isinstance(sha,str) and SHA.fullmatch(sha),"revisao QA invalida")
    jobdir=Path(jobdir);directory(jobdir,private=True)
    previous=(APP/"BUILD").read_text().strip()
    approved,archive=(GithubQA(read_token()).download(sha) if prepared is None else checked_prepared(sha,prepared))
    package=stage_package(approved,archive,jobdir,previous)
    # Imports come only from the bounded approved artifact, with no cached
    # active release modules reused for candidate unit migration.
    with candidate_modules(package) as (release,panel,manager):
        return apply_candidate(sha,jobdir,previous,approved,archive,package,release,panel,manager)


def apply_candidate(sha,jobdir,previous,approved,archive,package,release,panel,manager):
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        i=os.fstat(fd);require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and not i.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require((APP/"BUILD").read_text().strip()==previous and not pending_jobs(),"build mudou ou ha operacoes pendentes")
        panel.select_installed_units();before=release.record(APP,[panel.UNIT_DIR/n for n in panel.UNITS])
        require(before==json.loads((panel.CONFIG/"release.json").read_text()),"instalacao divergente")
        agent=manager.Installation(Path("/"),manager.System())
        with agent.locked():agent.verify()
        old_agent=file_sha(AGENT);new_agent=file_sha(package/"agent/src/server.py")
        credentials=credentials_metadata();runtime=runtime_metadata();panel.verify()
        database_sha=backup_database(jobdir)
        record={"sha":sha,"build":archive["build"],"previous":previous,"status":"preparing","artifact_id":approved["id"],"zip_sha256":approved["digest"],"tar_sha256":archive["tar_sha256"],"database_sha256":database_sha}
        marker=jobdir/"transaction.json";journal(marker,record,initial=True)
        panel_done=agent_done=False
        def health(build):
            require((APP/"BUILD").read_text().strip()==build,"versao ativa divergente")
            panel.verify()
            with agent.locked():agent.verify()
            require(credentials_metadata()==credentials and runtime_metadata()==runtime,"recursos ou credenciais alterados")
            with sqlite3.connect("file:"+str(DB)+"?mode=ro",uri=True,timeout=5) as database:
                require(database.execute("PRAGMA quick_check").fetchone()==("ok",),"SQLite divergente")
        try:
            release.transition("update",panel);panel_done=True
            if old_agent!=new_agent:
                with agent.locked():agent.refresh_code()
                agent_done=True
            require(file_sha(AGENT)==new_agent,"agente divergente")
            health(archive["build"])
            journal(marker,{**record,"status":"done"});return {"build":archive["build"],"sha":sha}
        except BaseException:
            try:
                if agent_done:
                    with agent.locked():agent.restore_code()
                if panel_done:release.transition("rollback",panel)
                require(file_sha(AGENT)==old_agent,"agente anterior divergente")
                health(previous);journal(marker,{**record,"status":"rolled_back"})
            except BaseException:
                journal(marker,{**record,"status":"review"});raise
            raise
    finally:os.close(fd)
