#!/bin/bash
# Preview QA: clean Debian 13 only. No public listeners.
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
case "$#:$*" in
  0:|1:--help) echo "Uso: bash install.sh --check | --install | --doctor | --stop"; exit 0 ;;
  1:--check) check; exit ;;
  1:--doctor) doctor; exit ;;
  1:--stop)
    root_only
    systemctl disable --now "$WEB" "$PHP"
    echo "Painel parado; dados e agente preservados."
    exit ;;
  1:--install) ;;
  *) die "Argumentos inválidos. Consulte --help." ;;
esac
root_only
[ -t 0 ] || die "Instalação requer terminal interativo para a senha local."
exec 9>/run/lock/vps-control-lite.lock
flock -n 9 || die "Outra instalação está em andamento."
check
echo "Instalação QA: somente loopback 127.0.0.1:8080; nenhum DNS, SSH ou firewall será alterado."
read -r -p 'Confirma Debian limpo e instalação APT? Digite SIM: ' answer
[ "$answer" = SIM ] || die "Cancelado."
# Block package service starts; mask stock units so defaults cannot expose port 80 on boot.
# Refuse an existing policy rather than replace it.
policy_owned=0
cleanup() {
    rc=$?
    trap - EXIT
    if [ "$policy_owned" = 1 ]; then
        if [ -f "$POLICY" ] && [ ! -L "$POLICY" ] &&
           cmp -s "$POLICY" "$ROOT/installer/lite/policy-rc.d"; then
            rm -- "$POLICY"
        else
            echo "AVISO: policy-rc.d mudou; preservado para revisão." >&2
        fi
    fi
    if [ "$rc" != 0 ]; then
        echo "Falha: preserve o estado para diagnóstico. Não repita --install sobre instalação parcial." >&2
        echo "As unidades padrão podem permanecer mascaradas para evitar exposição." >&2
        systemctl disable --now "$WEB" "$PHP" >/dev/null 2>&1 || true
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
( set -o noclobber; cat "$ROOT/installer/lite/policy-rc.d" > "$POLICY" )
policy_owned=1
chmod 0755 "$POLICY"
systemctl mask nginx.service php8.4-fpm.service
apt-get update
apt-get install -y --no-install-recommends nginx php8.4-fpm php8.4-sqlite3 php8.4-cli python3 apache2-utils curl
# Existing reviewed agent manager owns its own installation and rollback.
python3 -I -B installer/debian/manage_agent.py install
install -d -m 0755 "$CONF" "$APP" "$APP/web"
install -m 0644 installer/lite/nginx.conf installer/lite/php-fpm.conf "$CONF/"
install -m 0644 src/public/index.php "$APP/web/index.php"
install -m 0644 VERSION BUILD "$APP/"
echo "Crie a senha do usuário admin (recomenda-se uma senha única de pelo menos 20 caracteres)."
( umask 077; htpasswd -cB -C 10 "$CONF/users" admin )
chown root:www-data "$CONF/users"
chmod 0640 "$CONF/users"
install -m 0644 "installer/lite/$WEB" "installer/lite/$PHP" /etc/systemd/system/
systemctl daemon-reload
# ExecStartPre validates configuration after systemd creates runtime directories.
systemctl enable --now "$PHP"
systemctl enable --now "$WEB"
for attempt in {1..20}; do
    if [ -S /run/vps-control-lite-php/php.sock ] &&
       [ "$(curl --noproxy '*' --max-time 1 -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/ || true)" = 401 ]; then
        break
    fi
    sleep 1
done
doctor
echo "OK. Acesse apenas por túnel SSH local 8080 -> 127.0.0.1:8080. Usuário: admin."
echo "Nenhum painel público foi configurado."
