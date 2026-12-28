#!/bin/bash
# Install an experimental QA release from a reviewed Git checkout.
set -Eeuo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C
umask 077
cd -- "$(dirname -- "$0")"
die() { printf 'ERRO: %s\n' "$*" >&2; exit 1; }
usage() {
    printf '%s\n' 'VPS Control — instalação via Git (QA)' \
        'bash install-from-git.sh           Diagnóstico sem mudanças' \
        'bash install-from-git.sh --check   Diagnóstico sem mudanças' \
        'sudo bash install-from-git.sh --install   Preparar e instalar em Debian 13 limpo' \
        'sudo bash install-from-git.sh --doctor    Diagnosticar painel instalado'
}
case ${1:---check} in
    --help|-h) usage; exit 0;;
    --check) exec /bin/bash ./install.sh --qa-status;;
    --doctor) exec /bin/bash ./install.sh --doctor;;
    --install) ;;
    *) usage; exit 2;;
esac
[ "$#" = 1 ] || die "Argumentos inválidos."
[ "$(id -u)" = 0 ] || die "Execute com sudo ou no console root."
[ -t 0 ] && [ -t 1 ] || die "Use um terminal interativo."
for path in /etc/vps-control-panel /opt/vps-control-panel /var/lib/vps-control-panel \
            /etc/vps-control-lite /opt/vps-control-lite /etc/vps-control /opt/vps-control \
            /var/lib/vps-control /var/lib/vps-control-agent-installer /run/vps-control; do
    [ ! -e "$path" ] && [ ! -L "$path" ] || die "Instalação anterior ou parcial detectada em $path. Use --check; não sobrescreva."
done
sh installer/debian/preflight.sh --inspect
[ "$(cat /proc/1/comm)" = systemd ] || die "Requer systemd como PID 1."
command -v git >/dev/null || die "Git indisponível."
[ "$(stat -c %u .)" = 0 ] || die "Clone o repositório em uma sessão root (sudo -i), em diretório privado."
[ "$(git rev-parse --show-toplevel)" = "$PWD" ] || die "Execute na raiz do checkout Git."
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "Arquivos versionados modificados; use checkout revisado."
origin=$(git remote get-url origin)
case "$origin" in
    https://github.com/uilian-caetano/vps-control.git|https://github.com/uilian-caetano/vps-control) ;;
    *) die "Origem Git diferente do repositório oficial.";;
esac
revision=$(git rev-parse --verify HEAD)
printf 'Versão: %s | Build: %s\nCommit: %s\n' "$(cat VERSION)" "$(cat BUILD)" "$revision"
echo "Versão experimental. Confira o commit no GitHub antes de executar como root."
echo "Este fluxo é exclusivo para QA limpa, sem dados reais. Não altera DNS nem abre acesso público."
echo "Instalará ferramentas de empacotamento APT e dependências Composer; elas permanecerão no servidor."
echo "Crie um snapshot recuperável antes de continuar."
read -r -p 'Digite PREPARAR para confirmar: ' answer
[ "$answer" = PREPARAR ] || die "Cancelado."
# Separate lock: setup takes its own installation locks later.
exec 8>>/run/lock/vps-control-git-bootstrap.lock
flock -n 8 || die "Outra preparação via Git está em andamento."
work=$(mktemp -d /var/backups/vps-control-git.XXXXXXXX)
printf 'Área privada de pacote e diagnóstico: %s\n' "$work"
trap 'printf "Operação interrompida. Preserve %s e verifique o estado antes de repetir.\n" "$work" >&2' ERR
export DEBIAN_FRONTEND=noninteractive
apt-get update --error-on=any
packages=(ca-certificates composer php8.4-cli php8.4-sqlite3 python3 unzip)
apt=(-o APT::Get::Assume-Yes=false --no-remove --no-upgrade --no-install-recommends)
[ -z "$(dpkg --audit)" ] || die "dpkg possui pendências."
apt-get "${apt[@]}" -s install "${packages[@]}" > "$work/apt-plan.txt"
cat "$work/apt-plan.txt"
if grep -Eq '^(Remv|Purg) |^Inst [^ ]+ \[' "$work/apt-plan.txt"; then
    die "Plano inclui remoção ou atualização de pacote instalado."
fi
read -r -p 'Confirma instalar as ferramentas listadas? Digite SIM: ' answer
[ "$answer" = SIM ] || die "Cancelado."
apt-get "${apt[@]}" -s install "${packages[@]}" > "$work/apt-plan-recheck.txt"
cmp -s "$work/apt-plan.txt" "$work/apt-plan-recheck.txt" || die "Plano APT mudou."
apt-get --no-remove --no-upgrade --no-install-recommends -y install "${packages[@]}" 2>&1 | tee "$work/apt-tools.log"
[ "$(git rev-parse --verify HEAD)" = "$revision" ] || die "Commit mudou."
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "Checkout mudou."
# Composer reads only the reviewed lock file from git archive; plugins/scripts disabled
# by package.sh. Keep its configuration isolated from the administrator's home.
mkdir -m 0700 "$work/composer-home" "$work/composer-cache"
export COMPOSER_HOME="$work/composer-home"
export COMPOSER_CACHE_DIR="$work/composer-cache"
export COMPOSER_ALLOW_SUPERUSER=1
bash installer/debian/package.sh "$work/dist"
archive="vps-control-$(cat BUILD).tar.gz"
(cd "$work/dist" && sha256sum -c "$archive.sha256")
mkdir -m 0700 "$work/pacote"
tar -xzf "$work/dist/$archive" -C "$work/pacote"
[ "$(cat "$work/pacote/REVISION")" = "$revision" ] || die "Commit do pacote divergente."
printf "Pacote pronto em %s/pacote. O próximo menu instala a base e o perfil escolhido.\n" "$work"
echo "Para 1 GB, escolha 2 (Essencial). Recomendações são opcionais."
/bin/bash "$work/pacote/install.sh" --setup
echo "Executando diagnóstico. Se a instalação foi cancelada, nenhuma ativação é presumida."
[ -f /etc/vps-control-panel/release.json ] || die "Painel não registrado. Preserve o pacote e os logs."
/bin/bash "$work/pacote/install.sh" --doctor
echo "Painel local: https://127.0.0.1:18443/ (túnel SSH necessário para navegador remoto)."
echo "Usuário inicial: admin-vps. Configure TOTP no primeiro acesso."
echo "Guarde o pacote para manutenção: $work/pacote"
