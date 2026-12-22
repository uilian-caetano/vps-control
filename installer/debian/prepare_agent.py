"""Inspect destinations and assemble a fresh installation tree for review."""

import argparse
import hashlib
import json
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parents[2]
FILES = {
    "opt/vps-control/agent/server.py": "agent/src/server.py",
    "etc/systemd/system/vps-control-agent.socket": "installer/templates/vps-control-agent.socket",
    "etc/systemd/system/vps-control-agent.service": "installer/templates/vps-control-agent.service",
    "etc/sysusers.d/vps-control.conf": "installer/templates/vps-control-sysusers.conf",
    "etc/tmpfiles.d/vps-control.conf": "installer/templates/vps-control-tmpfiles.conf",
}
FRESH_PATHS = ("opt/vps-control", "etc/vps-control", "run/vps-control", "var/lib/vps-control")
UNIT_NAMES = ("vps-control-agent.socket", "vps-control-agent.service")
UNIT_DIRS = ("run/systemd/system", "usr/local/lib/systemd/system", "usr/lib/systemd/system")
CONFIG_DIRS = (
    "run/sysusers.d",
    "run/tmpfiles.d",
    "usr/local/lib/sysusers.d",
    "usr/local/lib/tmpfiles.d",
    "usr/lib/sysusers.d",
    "usr/lib/tmpfiles.d",
)
SERVICE_NAMES = {"vps-control-ipc", "vps-control-agent", "vps-control-panel"}


def find_conflicts(root, *, check_accounts=True):
    conflicts = set()
    paths = (
        *FILES,
        *FRESH_PATHS,
        *(f"{directory}/{unit}" for directory in UNIT_DIRS for unit in UNIT_NAMES),
        *(
            f"{directory}/{unit}.d"
            for directory in ("etc/systemd/system", *UNIT_DIRS)
            for unit in UNIT_NAMES
        ),
        *(f"{directory}/vps-control.conf" for directory in CONFIG_DIRS),
    )
    for relative in paths:
        current = root
        for part in PurePosixPath(relative).parts[:-1]:
            current /= part
            if current.is_symlink() or (current.exists() and not current.is_dir()):
                conflicts.add(current.relative_to(root).as_posix())
                break
        else:
            path = root / relative
            if path.exists() or path.is_symlink():
                conflicts.add(relative)

    etc = root / "etc"
    if not check_accounts or etc.is_symlink():
        return sorted(conflicts)
    for filename in ("passwd", "group"):
        path = etc / filename
        if path.is_symlink() or (path.exists() and not path.is_file()):
            conflicts.add(f"etc/{filename}")
        elif path.is_file():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                name, _, _ = line.partition(":")
                if name in SERVICE_NAMES:
                    conflicts.add(f"etc/{filename} ({name})")
    return sorted(conflicts)


def write_stage(stage, files):
    """Create a new directory and remove only our own entries if staging fails."""
    manifest = {
        relative: {"mode": "0644", "sha256": hashlib.sha256(content).hexdigest()}
        for relative, content in files.items()
    }
    manifest_content = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")

    with ExitStack() as cleanup:
        stage.mkdir(mode=0o700)
        cleanup.callback(stage.rmdir)
        directories = {stage}
        for relative, content in (*files.items(), ("manifest.json", manifest_content)):
            path = stage
            for part in PurePosixPath(relative).parts[:-1]:
                path /= part
                if path not in directories:
                    path.mkdir(mode=0o755)
                    cleanup.callback(path.rmdir)
                    directories.add(path)
            path = stage / relative
            with path.open("xb") as output:
                cleanup.callback(path.unlink)
                output.write(content)
            path.chmod(0o644)
        cleanup.pop_all()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Prepara a instalação inicial do agente VPS Control.")
    parser.add_argument(
        "--target-root", type=Path, default=Path("/"),
        help="raiz existente para verificar colisões (padrão: /)",
    )
    command = parser.add_subparsers(dest="mode", required=True)
    command.add_parser("check", help="somente verifica caminhos e identidades locais")
    stage_parser = command.add_parser("stage", help="cria um diretório novo com o plano e arquivos")
    stage_parser.add_argument("directory", type=Path)
    args = parser.parse_args(argv)

    try:
        root = args.target_root
        if root.is_symlink() or not root.is_dir():
            raise ValueError("a raiz de inspeção precisa ser um diretório existente")
        conflicts = find_conflicts(root.resolve(strict=True))
        if conflicts:
            for conflict in conflicts:
                print(f"BLOQUEIO /{conflict}")
            return 1

        if args.mode == "stage":
            source_files = {target: (REPO / source).read_bytes() for target, source in FILES.items()}
            write_stage(args.directory, source_files)
            print(f"Área de revisão criada: {args.directory}")

        print("Destinos verificados sem colisões nos caminhos previstos.")
    except (ValueError, OSError) as error:
        print(f"ERRO {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
