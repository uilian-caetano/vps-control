"""Root worker for an allowlisted optional component. No arbitrary commands.
APT failures require operator review; never automatically remove packages.
"""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer/debian"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_host import APT, ENV, changes, require, run
from server import validate_dependency_request,dependency_plan,dependency_summary,DEPENDENCY_REASONS,review_plan,review_attempt

QUEUE = Path("/var/lib/vps-control-agent-jobs")
STATE = Path("/var/lib/vps-control-component-worker")
POLICY = Path("/usr/sbin/policy-rc.d")
CATALOG = {
    "python": (("python3-venv", "gunicorn", "uvicorn"), ("gunicorn.service", "gunicorn.socket"), ()),
    "certbot": (("certbot",), ("certbot.service", "certbot.timer"), ("/etc/letsencrypt",)),
    "redis": (("redis-server",), ("redis-server.service",), ("/etc/redis", "/var/lib/redis")),
    "mariadb": (("mariadb-server", "php8.4-mysql"), ("mariadb.service", "mariadb.socket"),
                ("/var/lib/mysql", "/etc/mysql/mariadb.conf.d")),
}
UNITS = Path("/etc/systemd/system")
JOB = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
TTL = 900


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(path, status):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        name = out.name
        json.dump(status if isinstance(status,dict) else {"status": status}, out)
        out.flush()
        os.fchmod(out.fileno(), 0o644)
        os.fsync(out.fileno())
    os.replace(name, path)
    sync_dir(path.parent)


def read_request(path, uid):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd) as source:
        info = os.fstat(source.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == uid and info.st_nlink == 1
                and not info.st_mode & 0o077 and 1 <= info.st_size <= 256, "pedido inválido")
        require(0 <= time.time() - info.st_mtime <= TTL, "pedido expirado")
        component = source.read(257)
        if component.startswith("{"):
            value=json.loads(component)
            require(validate_dependency_request(value),"manutencao invalida")
            return value
        require(component in CATALOG, "componente indisponível")
        return component


def capacity(component="python"):
    require(component in CATALOG, "componente indisponível")
    code = 'require $argv[1]; $p=\\VpsControl\\Capacity::additions(\\VpsControl\\Capacity::inventory(),[$argv[2]]); exit($p["bloqueios"]?1:0);'
    subprocess.run(["/usr/bin/php8.4", "-r", code, str(ROOT / "src/app/Capacity.php"), component],
                   check=True, timeout=15, env=ENV)


def installed(package):
    result = subprocess.run(["/usr/bin/dpkg-query", "-W", "-f=$"+"{db:Status-Status}", package],
                            text=True, capture_output=True, timeout=10, env=ENV)
    return result.returncode == 0 and result.stdout.strip() == "installed"


def plan(component="python"):
    packages, _, _ = CATALOG[component]
    require(not run("/usr/bin/dpkg", "--audit").strip(), "dpkg requer revisão")
    planned = changes(run(*APT, "-s", "install", *packages))
    require(set(packages) <= {name.split(":")[0] for name, _ in planned}, "plano divergente")
    return planned


def check_fresh(component):
    packages, units, paths = CATALOG[component]
    require(not any(installed(p) for p in packages), "instalação parcial ou externa; revise")
    require(not any(os.path.lexists(p) for p in paths), "configuração ou dados existentes")
    for unit in units:
        require(not os.path.lexists(UNITS / unit), "unidade existente")
        require(run("/usr/bin/systemctl", "show", "-p", "LoadState", "--value", unit).strip()
                == "not-found", "unidade carregada")


def maria_preparation_state():
    from site_mariadb_prepared import verify_prepared
    present=[installed(p) for p in CATALOG["mariadb"][0]]
    receipt=STATE/"mariadb-prepared.json"
    if all(present):
        require(verify_prepared(receipt) is True,"preparo MariaDB não comprovado")
        return "prepared"
    require(not any(present) and not os.path.lexists(receipt),"preparo MariaDB parcial exige revisão")
    check_fresh("mariadb")
    return "fresh"


def prepare(logdir, component="python"):
    packages, units, _ = CATALOG[component]
    maria_fresh=False
    if component=="mariadb":
        state=maria_preparation_state()
        if state=="prepared":return
        require(state=="fresh","preparo MariaDB não comprovado")
        maria_fresh=True
    elif all(installed(p) for p in packages):
        return
    capacity(component)
    check_fresh(component)
    require(not os.path.lexists(POLICY), "policy-rc.d existente")
    planned = plan(component)
    (logdir / "plan.json").write_text(json.dumps({"component": component, "packages": planned, "masked_units": units}))
    args = [name + "=" + version for name, version in planned]
    require(changes(run(*APT, "-s", "install", *args)) == planned, "plano APT alterado")
    capacity(component)
    check_fresh(component)
    if maria_fresh:require(maria_preparation_state()=="fresh","preparo MariaDB mudou")
    # Leave masks on failure: do not allow a partially configured service to start.
    for unit in units:
        (UNITS / unit).symlink_to("/dev/null")
    if units:
        run("/usr/bin/systemctl", "daemon-reload")
    policy = b"#!/bin/sh\nexit 101\n"
    fd = os.open(POLICY, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o755)
    identity = os.fstat(fd)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(policy)
            out.flush()
            os.fchmod(out.fileno(), 0o755)
        with (logdir / "apt.log").open("x") as log:
            subprocess.run([*APT, "-y", "install", *args], check=True, timeout=180,
                           env=ENV, stdout=log, stderr=subprocess.STDOUT)
        require(all(installed(p) for p in packages), "pacote ausente")
        for unit in units:
            require((UNITS / unit).is_symlink() and os.readlink(UNITS / unit)=="/dev/null"
                    and run("/usr/bin/systemctl", "show", "-p", "LoadState", "--value", unit).strip()=="masked",
                    "máscara divergente")
        require(not run("/usr/bin/dpkg", "--audit").strip(), "dpkg requer revisão")
        if maria_fresh:
            from site_mariadb_prepared import issue_after_fresh,verify_prepared
            receipt=STATE/"mariadb-prepared.json"
            issue_after_fresh(receipt,fresh_before=True,planned=planned)
            require(verify_prepared(receipt) is True,"recibo MariaDB não comprovado")
    finally:
        info = POLICY.lstat()
        require((info.st_dev, info.st_ino) == (identity.st_dev, identity.st_ino)
                and stat.S_ISREG(info.st_mode) and POLICY.read_bytes() == policy, "política alterada")
        POLICY.unlink()


def dependency_reason(error,default):
    """Never project an exception body, APT output, token or filesystem path."""
    message=str(error)
    exact={
        "fila QA ocupada":"queue","operacoes pendentes":"queue","aguarde proxima atualizacao QA antes do ensaio":"window",
        "instalação anterior requer revisão":"prior-review","manutencao anterior exige revisao":"prior-review",
        "plano aprovado mudou":"stale-plan","instalacao parcial/existente exige revisao":"packages",
        "Python parcial exige revisao":"packages","componente PAM SFTP nao preparado":"packages","prepare os componentes Python":"packages",
        "capacidade Python insuficiente":"capacity","duas releases compativeis obrigatorias":"release",
        "release ativa divergente":"release","release rollback divergente":"release","agente ativo diverge da release":"release",
        "painel local indisponivel":"services","SSH administrativo alterado":"ssh","PAM administrativo divergente":"ssh",
        "SQLite invalido ou integridade divergente":"schema","colunas inesperadas":"schema",
        "homologacao exige acessos SFTP retirados":"sftp-preflight","ensaio exige SFTP vazio":"sftp-preflight",
        "retenção requer revisão":"retention",
        "simulacao APT expirou":"apt-command","simulacao APT falhou":"apt-command","simulacao APT indisponivel":"apt-command",
        "origem APT fora de Debian 13":"apt-origin",
        "upgrade Python fora da revisao Debian 13":"apt-runtime","runtime Python precisa atualizar como conjunto":"apt-runtime",
        "venv nao corresponde ao runtime":"apt-runtime","versao anterior divergente":"apt-runtime",
        "upgrade fora do escopo Python":"apt-scope","dependencias Python divergentes":"apt-scope","acao APT extra":"apt-scope",
        "remocao proibida":"apt-scope","remoção proibida":"apt-scope","libuv sem dependencia uvloop":"apt-scope",
        "plano PAM divergente":"apt-scope","plano APT ambiguo":"apt-format","plano APT invalido":"apt-format",
        "plano APT inválido":"apt-format","versao APT divergente":"apt-format","instalacoes APT incompletas":"apt-format",
        "pacote ou versão inválida":"apt-format","simulacao com versoes fixadas mudou":"apt-recheck"}
    if default in ("plan","stale-plan") and any(message.startswith(prefix) for prefix in
         ("instalacao fora do escopo ou pacote existente: ","dependência fora do escopo: ","alteração de pacote existente: ")):
        return "apt-scope"
    return exact.get(message,default if default in DEPENDENCY_REASONS else "unknown")


def record_dependency(component,job,status,reason=None):
    if not isinstance(component,dict) or component.get("component") not in ("python","sftp-password") or not validate_dependency_request(component):return
    value={"component":component["component"],"action":component["action"],"job":job,"status":status,
           "reason":reason,"checked_at":int(time.time())}
    require(dependency_summary(value,component["component"],int(time.time())) is not None,"resumo manutencao invalido")
    folder=STATE/"dependency-status"
    if not os.path.lexists(folder):
        folder.mkdir(mode=0o755);folder.chmod(0o755);sync_dir(STATE)
    info=folder.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid() and stat.S_IMODE(info.st_mode)==0o755,"resumo manutencao inseguro")
    target=folder/(component["component"]+".json")
    if os.path.lexists(target):
        i=target.lstat()
        require(stat.S_ISREG(i.st_mode) and i.st_uid==os.geteuid() and i.st_nlink==1
                and stat.S_IMODE(i.st_mode)==0o644 and 0<i.st_size<=2048,"resumo manutencao inseguro")
    publish(target,value)


def safe_summary(component,job,status,reason=None):
    # A failed diagnostic projection never claims or changes an operation's
    # real result; the individual job remains the source of truth.
    try:record_dependency(component,job,status,reason)
    except (OSError,RuntimeError,ValueError,TypeError):print("component summary unavailable",flush=True)


def record_review_attempt(job,status,reason=None):
    value={"job":job,"status":status,"reason":reason,"checked_at":int(time.time())}
    require(review_attempt(value,int(time.time())) is not None,"resultado revisao invalido")
    folder=STATE/"dependency-status"
    if not os.path.lexists(folder):
        folder.mkdir(mode=0o755);folder.chmod(0o755);sync_dir(STATE)
    i=folder.lstat()
    require(stat.S_ISDIR(i.st_mode) and i.st_uid==os.geteuid() and stat.S_IMODE(i.st_mode)==0o755,"resumo revisao inseguro")
    target=folder/"review-apply.json"
    if os.path.lexists(target):
        i=target.lstat()
        require(stat.S_ISREG(i.st_mode) and i.st_uid==os.geteuid() and i.st_nlink==1 and stat.S_IMODE(i.st_mode)==0o644 and 0<i.st_size<=2048,"resumo revisao inseguro")
    publish(target,value)


def review_failure(error):
    return {"prova de revisao mudou":"stale-plan","marcador de revisao mudou":"stale-plan",
            "fila QA ocupada":"queue","operacoes pendentes":"queue",
            "aguarde proxima atualizacao QA antes do ensaio":"window",
            "estado QA invalido":"qa-state","atualizacao QA em curso ou desativada":"qa-state"}.get(str(error),"unknown")


def process(path, uid):
    job = path.name.split(".")[0]
    result = STATE / (job + ".json")
    blocked = STATE / "needs-review"
    status = "refused";component=None;reason="request"
    if result.exists():
        previous = json.loads(result.read_text())
        status = "review" if previous.get("status") == "running" else previous
        try:component=read_request(path,uid)
        except (OSError,RuntimeError,ValueError):pass
        reason="prior-review"
    else:
        try:
            component = read_request(path, uid)
            maintenance=isinstance(component,dict)
            if maintenance and component["action"] in {"review-plan","review-apply"}:
                from component_review import inspect,clear
                if component["action"]=="review-plan":
                    status={"status":"review-plan","review":review_plan(inspect(job))}
                else:
                    try:
                        status=clear(job,component["approval"],confirm=True,snapshot=component["snapshot"])
                        require(status=={"status":"review-cleared"},"liberacao nao confirmada")
                    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
                        status={"status":"review-refused","reason":review_failure(exc)}
                    try:record_review_attempt(job,status["status"],status.get("reason"))
                    except (OSError,RuntimeError,ValueError,TypeError):print("review summary unavailable",flush=True)
                publish(result,status);path.unlink(missing_ok=True)
                print("component review",job,status["status"],flush=True)
                return
            if maintenance and component["action"]=="plan":
                reason="plan"
                from site_dependency_maintenance import root_plan,safe_public_plan
                # Main already holds install/panel locks; plan is read only.
                value=safe_public_plan(root_plan(component["component"],job))
                status={"status":"plan","plan":dependency_plan(value)}
                publish(result,status)
                safe_summary(component,job,"plan")
                path.unlink(missing_ok=True)
                print("component plan",job,"ready",flush=True)
                return
            if blocked.exists():
                status = "review"
                reason="prior-review"
                raise RuntimeError("instalação anterior requer revisão")
            if maintenance:
                # A stale plan is rejected before creating a review marker
                # or touching packages. The executor revalidates it again.
                if component["action"]=="sftp-smoke":
                    reason="sftp-preflight"
                    from site_sftp_password_maintenance import preflight
                    preflight(job,confirm=True,snapshot_confirmed=component["snapshot"])
                elif component["action"]=="python-smoke":
                    reason="python-preflight"
                    from site_python_qa_smoke import preflight
                    preflight(job,confirm=True,snapshot_confirmed=component["snapshot"])
                else:
                    reason="stale-plan"
                    from site_dependency_maintenance import root_plan
                    require(root_plan(component["component"],job)["approval"]==component["approval"],
                            "plano aprovado mudou")
            if not maintenance:
                capacity(component)
                # Existing or partial MariaDB is rejected before any global
                # review marker is created; never mint a fresh receipt late.
                if component=="mariadb":maria_preparation_state()
            reason="retention"
            # Bound retained jobs. Never overwrite or delete diagnostic evidence.
            require(len(list(STATE.glob("*.json"))) < 100, "retenção requer revisão")
            logdir = STATE / (job + ".private")
            logdir.mkdir(mode=0o700)
            with blocked.open("x") as marker:
                marker.write(job)
                marker.flush()
                os.fsync(marker.fileno())
            sync_dir(STATE)
            publish(result, "running")
            safe_summary(component,job,"running")
            status = "review"
            success="prepared"
            if maintenance:
                if component["action"]=="sftp-smoke":
                    reason="sftp-smoke"
                    from site_sftp_password_maintenance import verify_and_enable
                    value=verify_and_enable(job,confirm=True,snapshot_confirmed=component["snapshot"])
                    require(value=={"status":"done","password_ready":True},"ensaio SFTP nao confirmado")
                    success="sftp-ready"
                elif component["action"]=="python-smoke":
                    reason="python-smoke"
                    from site_python_ready import verify_and_enable
                    value=verify_and_enable(job,confirm=True,snapshot_confirmed=component["snapshot"])
                    require(value=={"status":"done","python_ready":True},"ensaio Python nao confirmado")
                    success="python-ready"
                else:
                    reason="apply"
                    from site_dependency_maintenance import apply
                    value=apply(component["component"],component["approval"],snapshot_confirmed=component["snapshot"],
                                confirm=True,job=job,already_locked=True)
                    require(value.get("status")=="done","manutencao nao confirmada")
            else:prepare(logdir, component)
            publish(result, success)
            blocked.unlink()
            sync_dir(STATE)
            status = success
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            reason=dependency_reason(exc,reason)
            print("component prepare", job, type(exc).__name__, flush=True)
    publish(result, status)
    code=status.get("status") if isinstance(status,dict) else status
    if code in {"refused","review"}:safe_summary(component,job,code,reason)
    else:safe_summary(component,job,code)
    path.unlink(missing_ok=True)
    print("component prepare", job, status, flush=True)


def main():
    require(os.geteuid() == 0, "worker requer root")
    require(Path("/proc/1/comm").read_text().strip() == "systemd", "systemd necessário")
    uid = pwd.getpwnam("vps-control-agent").pw_uid
    if not QUEUE.exists():
        return
    q = QUEUE.lstat()
    require(stat.S_ISDIR(q.st_mode) and q.st_uid == uid and not q.st_mode & 0o077, "fila inválida")
    info = STATE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022, "estado inválido")
    requests = sorted(p for p in QUEUE.glob("*.component-request") if JOB.fullmatch(p.name.split(".")[0]))
    if not requests:
        return
    with contextlib.ExitStack() as stack:
        for name in ("/run/vps-control-install.lock", "/run/lock/vps-control-panel-dev.lock"):
            lock = stack.enter_context(open(name, "a"))
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
        from site_backup_active_request import pending
        from site_log_migration import pending as logs_pending
        if pending() or logs_pending():return
        process(requests[0], uid)


if __name__ == "__main__":
    main()
