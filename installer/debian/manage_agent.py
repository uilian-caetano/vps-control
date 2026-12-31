"""Install and roll back the initial VPS Control agent on Debian 13."""

import argparse
import contextlib
import fcntl
import grp
import hashlib
import json
import os
import pwd
import signal
import socket
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

# The entry point can be run with -I, including from a verified temporary bundle.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_agent import FILES, REPO, SERVICE_NAMES, find_conflicts  # noqa: E402

AGENT = "vps-control-agent"
PANEL = "vps-control-panel"
IPC = "vps-control-ipc"
SOCKET = f"{AGENT}.socket"
SERVICE = f"{AGENT}.service"
UNIT_DIR = "etc/systemd/system"
ENABLE_LINK = f"{UNIT_DIR}/sockets.target.wants/{SOCKET}"
RUN_DIRECTORY = "run/vps-control"
STATE_DIRECTORY = "var/lib/vps-control-agent-installer"
SERVER_CODE = "opt/vps-control/agent/server.py"
PAYLOADS = (*FILES, ENABLE_LINK)
DIRECTORIES = {
    str(parent) for path in (*PAYLOADS, RUN_DIRECTORY)
    for parent in Path(path).parents if str(parent) != "."
}
DIRECTORIES.add(RUN_DIRECTORY)

PING_CLIENT = """
import json, socket, sys
with socket.socket(socket.AF_UNIX) as peer:
    peer.settimeout(5)
    peer.connect(sys.argv[1])
    peer.sendall(sys.argv[2].encode() + b"\\n")
    with peer.makefile("rb") as reply:
        first = reply.readline(8193)
        if not first.endswith(b"\\n") or reply.read(1):
            raise SystemExit("resposta incompleta ou múltipla")
        print(first.decode().strip())
"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def fingerprint(path):
    info = path.lstat()
    result = {"device": info.st_dev, "inode": info.st_ino}
    if stat.S_ISREG(info.st_mode):
        with path.open("rb") as contents:
            result["sha256"] = hashlib.file_digest(contents, "sha256").hexdigest()
        result["mode"] = stat.S_IMODE(info.st_mode)
        result["uid"] = info.st_uid
        result["gid"] = info.st_gid
    elif stat.S_ISLNK(info.st_mode):
        result["link"] = os.readlink(path)
    return result


def existing_fingerprint(path):
    try:
        return fingerprint(path)
    except FileNotFoundError:
        return None


def run(*command, allow_failure=False):
    result = subprocess.run(command, text=True, capture_output=True, timeout=35, check=False)
    if result.returncode and not allow_failure:
        raise RuntimeError(f"{command[0]} {command[1]}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.strip()


class System:
    def ctl(self, *args, allow_failure=False):
        return run("systemctl", "--no-pager", "--no-ask-password", *args, allow_failure=allow_failure)

    def show(self, name, field):
        return self.ctl("show", "-p", field, "--value", name, allow_failure=True)

    def names_exist(self):
        for lookup in (pwd.getpwnam, grp.getgrnam):
            for name in SERVICE_NAMES:
                try:
                    lookup(name)
                except KeyError:
                    continue
                return True
        return False

    def account_ids(self):
        agent, panel = pwd.getpwnam(AGENT), pwd.getpwnam(PANEL)
        ipc = grp.getgrnam(IPC)
        gids = [grp.getgrnam(name).gr_gid for name in (AGENT, PANEL)]
        require(
            0 < agent.pw_uid != panel.pw_uid > 0
            and agent.pw_shell.endswith("/nologin") and panel.pw_shell.endswith("/nologin")
            and [agent.pw_gid, panel.pw_gid] == gids
            and len({*gids, ipc.gr_gid, 0}) == 4
            and set(ipc.gr_mem) == {PANEL},
            "identidades do agente ou do painel não correspondem à política de instalação",
        )
        return {"agent": agent.pw_uid, "panel": panel.pw_uid, "ipc": ipc.gr_gid}

    def create_accounts(self, config):
        run("systemd-sysusers", str(config))
        return self.account_ids()

    def ping(self, path, agent_uid):
        request_id = str(uuid4())
        request = json.dumps({"version": 1, "request_id": request_id, "operation": "ping", "params": {}})
        answer = run("runuser", "-u", PANEL, "--", "/usr/bin/python3", "-I", "-B",
                     "-c", PING_CLIENT, str(path), request)
        require(json.loads(answer) == {
            "version": 1, "request_id": request_id, "ok": True, "result": {"status": "ok"},
        }, "resposta do agente fora do contrato")

        pid = int(self.show(SERVICE, "MainPID"))
        require(pid > 0, "o systemd não informou um agente em execução")
        uid = next(line for line in Path(f"/proc/{pid}/status").read_text().splitlines()
                   if line.startswith("Uid:"))
        require(int(uid.split()[2]) == agent_uid, "o agente executou com UID inesperado")

        with socket.socket(socket.AF_UNIX) as peer:
            peer.settimeout(5)
            peer.connect(str(path))
            try:
                peer.sendall(request.encode() + b"\n")
                reply = peer.recv(1)
            except (BrokenPipeError, ConnectionResetError):
                reply = b""
        require(reply == b"", "conexão do UID não autorizado recebeu resposta")


class Installation:
    def __init__(self, root, system):
        self.root = root
        self.system = system
        self.state_dir = root / STATE_DIRECTORY
        self.journal = self.state_dir / "state.json"
        self.owner = os.geteuid()
        self.state = {
            "format": 1, "phase": "absent", "files": {}, "dirs": {},
            "accounts": None, "accounts_pending": False, "systemd": False,
        }

    def directory(self, relative, *, create=False, gid=None, mode=0o755):
        current = self.root
        for name in Path(relative).parts:
            current /= name
            key = current.relative_to(self.root).as_posix()
            desired_gid = gid if key == relative else None
            if create:
                try:
                    current.mkdir(mode=mode if key == relative else 0o755)
                except FileExistsError:
                    pass
                else:
                    self.state["dirs"][key] = fingerprint(current)
                    self.save()
                    if desired_gid is not None:
                        os.chown(current, self.owner, desired_gid)
                        current.chmod(mode)
            info = current.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == self.owner
                    and not info.st_mode & 0o022, f"diretório inseguro: {current}")
        return current

    @contextlib.contextmanager
    def locked(self):
        self.directory("var/lib")
        with contextlib.suppress(FileExistsError):
            self.state_dir.mkdir(mode=0o700)
        state_info = self.state_dir.lstat()
        require(stat.S_ISDIR(state_info.st_mode) and state_info.st_uid == self.owner
                and stat.S_IMODE(state_info.st_mode) == 0o700, "diretório do registro inseguro")
        lock_fd = os.open(self.state_dir / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(lock_fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid == self.owner
                    and stat.S_IMODE(info.st_mode) == 0o600, "arquivo de bloqueio inseguro")
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.journal.exists() or self.journal.is_symlink():
                state_info = self.journal.lstat()
                require(stat.S_ISREG(state_info.st_mode) and state_info.st_uid == self.owner
                        and stat.S_IMODE(state_info.st_mode) == 0o600, "registro de instalação inseguro")
                loaded = json.loads(self.journal.read_text())
                require(loaded["format"] == 1 and loaded["phase"] in {"absent", "installing", "installed"}
                        and set(loaded["files"]) <= set(PAYLOADS)
                        and set(loaded["dirs"]) <= DIRECTORIES, "formato de registro inválido")
                self.state = loaded
            yield
        finally:
            os.close(lock_fd)

    def save(self):
        descriptor, name = tempfile.mkstemp(prefix=".state-", dir=self.state_dir)
        try:
            with os.fdopen(descriptor, "w") as output:
                json.dump(self.state, output, sort_keys=True)
                output.flush()
                os.fsync(output.fileno())
            os.replace(name, self.journal)
            sync_directory(self.state_dir)
        finally:
            Path(name).unlink(missing_ok=True)

    def publish(self, relative, data=None, *, link=None):
        destination = self.root / relative
        parent = self.directory(str(Path(relative).parent), create=True)
        temporary = parent / (".vps-control-" + uuid4().hex)
        if link is None:
            with temporary.open("xb") as output:
                try:
                    os.fchmod(output.fileno(), 0o644)
                    output.write(data)
                    output.flush()
                    os.fsync(output.fileno())
                except BaseException:
                    temporary.unlink()
                    raise
        else:
            temporary.symlink_to(link)
        try:
            self.state["files"][relative] = {
                "object": fingerprint(temporary), "temporary": temporary.name,
            }
            self.save()
            # Linking publishes a complete file atomically and fails when the destination exists.
            try:
                os.link(temporary, destination, follow_symlinks=False)
            except FileExistsError:
                del self.state["files"][relative]
                self.save()
                raise
            sync_directory(parent)
        finally:
            temporary.unlink()
        self.state["files"][relative].pop("temporary")
        self.save()

    def check_units(self):
        for unit in (SOCKET, SERVICE):
            relative = f"{UNIT_DIR}/{unit}"
            fragment = self.system.show(unit, "FragmentPath")
            require(fragment == str(self.root / relative), f"origem inesperada da unidade {unit}")
            require(not self.system.show(unit, "DropInPaths"), f"há configuração adicional em {unit}")

    def verify(self):
        require(self.state["phase"] in {"installing", "installed"}, "agente fora de uma instalação gerenciada")
        require(set(self.state["files"]) == set(PAYLOADS), "registro de arquivos incompleto")
        for relative, entry in self.state["files"].items():
            self.directory(str(Path(relative).parent))
            require(existing_fingerprint(self.root / relative) == entry["object"],
                    f"arquivo ausente ou alterado: /{relative}")
        account_ids = self.system.account_ids()
        require(account_ids == self.state["accounts"], "as identidades registradas mudaram")
        self.check_units()
        require(self.system.ctl("is-enabled", SOCKET) == "enabled", "socket não habilitado no boot")
        endpoint = self.root / RUN_DIRECTORY / "agent.sock"
        info = endpoint.lstat()
        require(stat.S_ISSOCK(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o660
                and info.st_uid == account_ids["agent"] and info.st_gid == account_ids["ipc"],
                "permissões ou proprietário do socket divergentes")
        self.system.ping(endpoint, account_ids["agent"])
        print("OK socket 0660, ping autorizado e UID externo rejeitado.", flush=True)

    def install(self):
        if self.state["phase"] == "installed":
            self.verify()
            print("OK instalação existente conferida.", flush=True)
            return
        require(self.state["phase"] == "absent", "há uma instalação interrompida; execute rollback antes de repetir")
        require(not self.state["accounts_pending"], "criação de contas interrompida; confira as contas locais")
        accounts = self.state["accounts"]
        if accounts is not None:
            require(self.system.account_ids() == accounts, "contas de serviço existentes divergem do registro")
        else:
            require(not self.system.names_exist(), "nomes de contas de serviço já utilizados")

        conflicts = find_conflicts(self.root, check_accounts=accounts is None)
        if existing_fingerprint(self.root / ENABLE_LINK) is not None:
            conflicts.append(ENABLE_LINK)
        require(not conflicts, "destinos ocupados: " + ", ".join(conflicts))
        for unit in (SOCKET, SERVICE):
            require(self.system.show(unit, "LoadState") == "not-found",
                    f"unidade já conhecida pelo systemd: {unit}")
        sources = {relative: (REPO / source).read_bytes() for relative, source in FILES.items()}

        self.state["phase"] = "installing"
        self.save()
        try:
            self.directory("opt/vps-control", create=True)
            require("opt/vps-control" in self.state["dirs"], "diretório de instalação apareceu durante a preparação")
            for relative, data in sources.items():
                self.publish(relative, data)
            if accounts is None:
                self.state["accounts_pending"] = True
                self.save()
                accounts = self.system.create_accounts(self.root / "etc/sysusers.d/vps-control.conf")
                self.state["accounts"] = accounts
                self.state["accounts_pending"] = False
                self.save()
            self.directory(RUN_DIRECTORY, create=True, gid=accounts["ipc"], mode=0o750)
            require(RUN_DIRECTORY in self.state["dirs"], "diretório de execução apareceu durante a instalação")
            self.publish(ENABLE_LINK, link=f"../{SOCKET}")
            self.state["systemd"] = True
            self.save()
            self.system.ctl("daemon-reload")
            self.check_units()
            self.system.ctl("start", SOCKET)
            self.verify()
            self.state["phase"] = "installed"
            self.save()
            print("OK agente instalado e socket habilitado para o boot.", flush=True)
        except (Exception, KeyboardInterrupt):
            print("Instalação interrompida. Tentando reverter somente os objetos registrados.", flush=True)
            self.rollback()
            raise

    def verify_static(self, exclude=()):
        require(self.state["phase"] == "installed" and set(self.state["files"]) == set(PAYLOADS),
                "agente fora de instalação gerenciada")
        for relative, entry in self.state["files"].items():
            self.directory(str(Path(relative).parent))
            if relative not in exclude:
                require(existing_fingerprint(self.root / relative) == entry["object"],
                        f"arquivo alterado: /{relative}")
        require(self.system.account_ids() == self.state["accounts"], "identidades alteradas")
        self.check_units()
        require(self.system.ctl("is-enabled", SOCKET) == "enabled", "socket não habilitado")

    def code_backup(self, marker):
        require(isinstance(marker, dict) and set(marker) == {"backup", "old", "new", "phase"}
                and marker["phase"] in ("prepared", "complete"), "registro de atualização inválido")
        name = marker["backup"]
        require(isinstance(name, str) and name.startswith("server-") and name.endswith(".py")
                and Path(name).name == name, "referência de backup inválida")
        path = self.state_dir / name
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == self.owner and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= 1024*1024,
                "backup de agente inseguro")
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == marker["old"], "backup de agente divergente")
        return path, data

    def replace_code(self, data, accepted):
        target = self.root / SERVER_CODE
        current = fingerprint(target)
        require(current.get("sha256") in accepted and current.get("uid") == self.owner
                and current.get("mode") == 0o644 and target.lstat().st_nlink == 1,
                "código do agente não reconhecido")
        fd, name = tempfile.mkstemp(prefix=".server-", dir=target.parent)
        temporary = Path(name)
        try:
            with os.fdopen(fd, "wb") as output:
                os.fchmod(output.fileno(), 0o644)
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
            require(fingerprint(target) == current, "código do agente alterado durante atualização")
            os.replace(temporary, target)
            sync_directory(target.parent)
        finally:
            temporary.unlink(missing_ok=True)
        self.state["files"][SERVER_CODE] = {"object": fingerprint(target)}
        self.save()

    def refresh_code(self):
        self.verify()
        previous = self.state.get("code_refresh")
        if previous is not None:
            require(previous["phase"] == "complete", "atualização interrompida; execute restore-code")
            previous_path, _ = self.code_backup(previous)
        source = REPO / FILES[SERVER_CODE]
        for parent in (REPO, *[REPO / part for part in Path(FILES[SERVER_CODE]).parents if str(part) != "."]):
            info = parent.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == self.owner and not info.st_mode & 0o022,
                    "diretório do pacote inseguro")
        info = source.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == self.owner and info.st_nlink == 1
                and not info.st_mode & 0o022 and info.st_size <= 1024*1024, "pacote de agente inseguro")
        data = source.read_bytes()
        compile(data, str(source), "exec")
        old_data = (self.root / SERVER_CODE).read_bytes()
        old, new = (hashlib.sha256(value).hexdigest() for value in (old_data, data))
        require(old == self.state["files"][SERVER_CODE]["object"]["sha256"], "código ativo divergente")
        if old == new:
            print("OK agente já corresponde ao pacote.", flush=True)
            return
        backup = self.state_dir / ("server-" + uuid4().hex + ".py")
        with backup.open("xb") as output:
            os.fchmod(output.fileno(), 0o600)
            output.write(old_data)
            output.flush()
            os.fsync(output.fileno())
        sync_directory(self.state_dir)
        marker = {"backup": backup.name, "old": old, "new": new, "phase": "prepared"}
        self.state["code_refresh"] = marker
        self.save()
        try:
            self.system.ctl("stop", SOCKET, SERVICE)
            self.replace_code(data, {old})
            self.system.ctl("start", SOCKET)
            self.verify()
            marker["phase"] = "complete"
            self.save()
        except BaseException:
            self.restore_code()
            raise
        if previous is not None:
            previous_path.unlink()
            sync_directory(self.state_dir)
        print("OK atualização do código do agente; socket, contas e unidades preservados.", flush=True)

    def restore_code(self):
        marker = self.state.get("code_refresh")
        require(marker is not None, "não há backup de código do agente")
        # An interrupted refresh might have swapped the inode before saving
        # the installation journal. Only the two recorded digests are accepted.
        self.verify_static(exclude={SERVER_CODE})
        backup, data = self.code_backup(marker)
        target = self.root / SERVER_CODE
        live = fingerprint(target)
        require(live.get("sha256") in {marker["old"], marker["new"]}
                and live.get("uid") == self.owner and live.get("mode") == 0o644
                and target.lstat().st_nlink == 1, "código externo; restauração recusada")
        self.system.ctl("stop", SOCKET, SERVICE)
        self.replace_code(data, {marker["old"], marker["new"]})
        self.system.ctl("start", SOCKET)
        self.verify()
        del self.state["code_refresh"]
        self.save()
        backup.unlink()
        sync_directory(self.state_dir)
        print("OK código anterior do agente restaurado.", flush=True)

    def rollback(self):
        require(self.state.get("code_refresh", {}).get("phase") != "prepared", "atualização de código interrompida; execute restore-code")
        if self.state["phase"] == "absent":
            print("OK nenhuma instalação ativa para reverter.", flush=True)
            return

        # Check every file before stopping services or removing files.
        for relative, entry in self.state["files"].items():
            path = self.root / relative
            if path.parent.exists() or path.parent.is_symlink():
                self.directory(str(Path(relative).parent))
            actual = existing_fingerprint(path)
            require(actual is None or actual == entry["object"], f"rollback preservou arquivo alterado: /{relative}")
        if self.state["systemd"]:
            loaded_units = []
            for unit in (SOCKET, SERVICE):
                fragment = self.system.show(unit, "FragmentPath")
                require(not fragment or fragment == str(self.root / UNIT_DIR / unit),
                        f"rollback preservou unidade externa: {unit}")
                if fragment:
                    require(not self.system.show(unit, "DropInPaths"), f"rollback preservou complemento de {unit}")
                    loaded_units.append(unit)
            if loaded_units:
                self.system.ctl("stop", *loaded_units)
            self.state["systemd"] = False
            self.save()

        for relative, entry in reversed(tuple(self.state["files"].items())):
            path = self.root / relative
            actual = existing_fingerprint(path)
            require(actual is None or actual == entry["object"], f"rollback preservou arquivo alterado: /{relative}")
            path.unlink(missing_ok=True)
            if "temporary" in entry:
                name = entry["temporary"]
                require(name.startswith(".vps-control-") and Path(name).name == name, "nome temporário inválido")
                pending = path.with_name(name)
                if existing_fingerprint(pending) == entry["object"]:
                    pending.unlink()
            if path.parent.is_dir():
                sync_directory(path.parent)

        for relative in sorted(self.state["dirs"], key=lambda name: len(Path(name).parts), reverse=True):
            path = self.root / relative
            if existing_fingerprint(path) == self.state["dirs"][relative]:
                try:
                    path.rmdir()
                except OSError:
                    print(f"AVISO diretório preservado: /{relative}.", flush=True)
            elif path.exists() or path.is_symlink():
                print(f"AVISO diretório substituído preservado: /{relative}.", flush=True)

        self.system.ctl("daemon-reload")
        self.state.pop("code_refresh", None)
        self.state.update(phase="absent", files={}, dirs={})
        self.save()
        print("OK rollback operacional concluído. Contas reservadas e registro foram preservados.", flush=True)


def interrupted(signum, _frame):
    raise InterruptedError(f"operação interrompida pelo sinal {signum}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Instala, verifica ou reverte o agente no Debian 13.")
    parser.add_argument("command", choices=("install", "verify", "rollback", "refresh-code", "restore-code"))
    args = parser.parse_args(argv)
    try:
        release = Path("/etc/os-release").read_text().splitlines()
        require(os.geteuid() == 0, "execute com privilégios administrativos")
        require("ID=debian" in release and any(v in release for v in ('VERSION_ID="13"', "VERSION_ID=13")),
                "instalação disponível para Debian 13")
        require(Path("/proc/1/comm").read_text().strip() == "systemd", "systemd não é o PID 1")
        os.umask(0o022)
        os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
        for signum in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(signum, interrupted)
        installation = Installation(Path("/"), System())
        with installation.locked():
            getattr(installation, args.command.replace("-", "_"))()
    except (OSError, KeyError, RuntimeError, ValueError, subprocess.TimeoutExpired, KeyboardInterrupt) as error:
        print(f"ERRO {error}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
