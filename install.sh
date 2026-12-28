#!/bin/bash
# Experimental QA: fresh Debian 13 or managed maintenance. No public listeners.
set -Eeuo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 022
cd -- "$(dirname -- "$0")"
ROOT="$PWD"
CONF=/etc/vps-control-lite
APP=/opt/vps-control-lite
WEB=vps-control-lite-web.service
PHP=vps-control-lite-php.service
POLICY=/usr/sbin/policy-rc.d
die() { echo "ERRO: $*" >&2; exit 1; }
root_only() { [ "$(id -u)" = 0 ] || die "Execute com sudo."; }
check() {
    sh installer/debian/preflight.sh --inspect
    [ "$(cat /proc/1/comm)" = systemd ] || die "systemd deve ser PID 1."
    for p in "$CONF" "$APP" "$POLICY" "/etc/nginx" "/etc/php/8.4/fpm" \
        /etc/systemd/system/"$WEB" /etc/systemd/system/"$PHP" \
        /etc/systemd/system/nginx.service /etc/systemd/system/php8.4-fpm.service; do
        [ ! -e "$p" ] && [ ! -L "$p" ] || die "Caminho existente: $p; não será alterado."
    done
    for pkg in nginx nginx-common php8.4-fpm; do
        if dpkg-query -W -f='${db:Status-Status}' "$pkg" 2>/dev/null | grep -qx installed; then
            die "Pacote existente: $pkg; esta build exige Debian limpo."
        fi
    done
    for unit in nginx.service php8.4-fpm.service "$WEB" "$PHP"; do
        [ "$(systemctl show -p LoadState --value "$unit")" = not-found ] || die "Unidade existente: $unit"
    done
    if ss -H -lnt | awk '$4 ~ /:8080$/ {found=1} END {exit !found}'; then
        die "Porta 8080 ocupada."
    fi
    echo "OK inspeção Lite QA. Nenhuma mudança aplicada."
}
doctor() {
    root_only
    local bad=0
    for unit in "$WEB" "$PHP" vps-control-agent.socket; do
        systemctl is-active "$unit" || bad=1
    done
    /usr/sbin/nginx -t -c "$CONF/nginx.conf" || bad=1
    /usr/sbin/php-fpm8.4 -t -y "$CONF/php-fpm.conf" || bad=1
    /usr/bin/python3 -I -B "$ROOT/installer/debian/manage_agent.py" verify || bad=1
    local status
    status=$(curl --noproxy '*' --max-time 5 -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/) || bad=1
    [ "$status" = 401 ] || { echo "ERRO: esperado HTTP 401 sem autenticação; recebido $status"; bad=1; }
    ss -H -lnt | awk '$4 ~ /:8080$/ {print; seen=1; if ($4 != "127.0.0.1:8080") bad=1} END {exit (!seen || bad)}' || bad=1
    [ -S /run/vps-control-lite-php/php.sock ] || bad=1
    local rendered
    rendered=$(runuser -u vps-control-panel -- /usr/bin/php "$APP/web/index.php") || bad=1
    if ! grep -q 'Ping OK' <<< "$rendered"; then echo "ERRO: painel sem ping do agente."; bad=1; fi
    if ! /usr/bin/php -r 'exit(extension_loaded("pdo_sqlite") ? 0 : 1);'; then bad=1; fi
    free -h
    df -h /
    return "$bad"
}
qa_status() {
    local managed=0 legacy=0 partial=0
    printf 'VPS Control %s · build %s\n' "$(cat VERSION)" "$(cat BUILD)"
    if [ -r REVISION ]; then printf 'Commit do pacote: %s\n' "$(cat REVISION)"; fi
    if [ -f /etc/vps-control-panel/release.json ]; then managed=1; fi
    for p in /etc/vps-control-lite /opt/vps-control-lite; do
        if [ -e "$p" ] || [ -L "$p" ]; then legacy=1; fi
    done
    for p in /etc/vps-control-panel /opt/vps-control-panel /var/lib/vps-control-panel /etc/vps-control /opt/vps-control /var/lib/vps-control /var/lib/vps-control-agent-installer /run/vps-control; do
        if [ -e "$p" ] || [ -L "$p" ]; then partial=1; fi
    done
    if [ "$managed" = 1 ]; then
        echo 'Instalação gerenciada detectada. Execute --doctor; atualização de agente/unidades exige revisão separada.'
    elif [ "$legacy" = 1 ]; then
        echo 'Instalação Lite anterior detectada. Preserve dados e snapshot; não execute --setup.'
    elif [ "$partial" = 1 ]; then
        echo 'Instalação parcial ou agente existente. Preserve dados; não execute --setup.'
    else
        echo 'Sem caminhos conhecidos de instalação. Confira preflight, serviços e snapshot antes de --setup.'
    fi
    if command -v free >/dev/null; then free -h; else grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo; fi
    df -h /
    if command -v ss >/dev/null; then ss -H -lnt; fi
    echo 'Somente diagnóstico. Nenhuma mudança aplicada.'
}
setup() {
    root_only
    [ -t 0 ] && [ -t 1 ] || die 'Use o console administrativo interativo.'
    [ -f vendor/autoload.php ] || die 'Use o pacote revisado com dependências Composer.'
    for p in /etc/vps-control-panel /opt/vps-control-panel /var/lib/vps-control-panel \
             /etc/vps-control-lite /opt/vps-control-lite /opt/vps-control /var/lib/vps-control; do
        [ ! -e "$p" ] && [ ! -L "$p" ] || die 'Instalação anterior ou parcial; execute --qa-status.'
    done
    sh installer/debian/preflight.sh --inspect
    echo 'Preparação da base é uma operação separada. A seleção de opcionais ocorre no menu seguinte.'
    /bin/bash ./install.sh --prepare
    /bin/bash ./install.sh --install
}
case ${1:-} in
  --qa-status) qa_status; exit 0;;
  --setup) setup; exit $?;;
  --help) echo 'bash install.sh [--qa-status | --setup | --check | --prepare | --doctor | --install | --dry-run | --repair | --update | --rollback | --reinstall | --uninstall | --plan 2..5 [componentes]]'; exit 0;;
  --prepare)
    root_only
    exec 9>>/run/vps-control-install.lock
    flock -n 9 || die "Outra instalação em andamento."
    exec /usr/bin/python3 -I -B installer/debian/prepare_host.py;;
  --check)
    if ! command -v php8.4 >/dev/null; then
        echo "Inspeção preliminar. A análise detalhada requer PHP 8.4 CLI."
        exec sh installer/debian/preflight.sh --inspect
    fi
    set -- 1;;
  --dry-run) shift; if [ "$#" = 0 ]; then set -- 3; fi; exec /bin/bash ./install.sh --plan "$@";;
  --repair|--update|--uninstall|--reinstall|--rollback)
    root_only
    exec /usr/bin/python3 -I -B installer/debian/panel_release.py "${1#--}";;
  --doctor) if [ -d /etc/vps-control-panel ]; then
      root_only
      /usr/bin/python3 -I -B installer/debian/manage_agent.py verify
      exec /usr/bin/python3 -I -B installer/debian/install_panel_dev.py verify
    fi
    if [ -d "$CONF" ]; then doctor; exit; fi; exec sh installer/debian/preflight.sh --inspect;;
  --plan) shift;;
  --install|'')
    printf '%s\n' '1 Analisar servidor' '2 Essencial' '3 Recomendada' '4 Personalizada' '5 Completa compatível' '6 Diagnóstico' '7 Reparar painel' '8 Atualizar painel' '9 Desinstalar painel' '0 Sair'
    read -r mode
    case "$mode" in
      0) exit 0;;
      7) exec /bin/bash ./install.sh --repair;;
      8) exec /bin/bash ./install.sh --update;;
      9) exec /bin/bash ./install.sh --uninstall;;
      6) exec /bin/bash ./install.sh --doctor;;
      [2345])
        items=()
        if [ "$mode" = 4 ]; then
            echo 'Escolha por espaço: python mariadb redis certbot. MySQL e e-mail pendentes.'
            read -ra items
        fi
        root_only
        [ -t 0 ] && [ -t 1 ] || die "Use um terminal interativo."
        [ -f vendor/autoload.php ] || die "Prepare as dependências Composer."
        exec 9>>/run/vps-control-install.lock
        flock -n 9 || die "Outra instalação em andamento."
        if [ -f /etc/vps-control-panel/release.json ]; then
            echo "Painel registrado. Conferindo estado sem reinstalar."
            exec /bin/bash ./install.sh --doctor
        fi
        /usr/bin/python3 -I -B installer/debian/manage_agent.py verify
        /usr/bin/python3 -I -B installer/debian/install_components.py "$mode" "${items[@]}"
        logger -t vps-control "Início da instalação do painel"
        if /usr/bin/python3 -I -B installer/debian/install_panel_dev.py install --admin admin-vps; then
            logger -t vps-control "Painel instalado"
            exit 0
        fi
        logger -t vps-control "Falha na instalação do painel"
        exit 1;;
      1) set -- "$mode";;
      *) exit 2;;
    esac;;
  *) exit 2;;
esac
command -v php8.4 >/dev/null || { echo 'Análise requer PHP 8.4 CLI. Nenhum pacote instalado.'; exit 1; }
exec php8.4 src/bin/capacity.php "$@"
