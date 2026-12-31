# Shared, read-only fresh-install gate for Git, package setup and preflight.
# Functions accept an explicit root only for disposable fixture tests. All
# production callers pass /; no command-line/environment host override.
vps_install_state() (
    root=${1:?raiz obrigatória}
    case "$root" in /*) ;; *) return 2 ;; esac
    root=${root%/}
    panel="$root/etc/vps-control-panel"
    # A marker is only a diagnostic hint; --doctor must verify its manifest.
    if [ -d "$panel" ] && [ ! -L "$panel" ] &&
       [ -f "$panel/release.json" ] && [ ! -L "$panel/release.json" ]; then
        printf '%s\n' managed
        return 0
    fi
    for path in "$root/etc/vps-control-lite" "$root/opt/vps-control-lite"; do
        if [ -e "$path" ] || [ -L "$path" ]; then
            printf '%s\n' legacy
            return 0
        fi
    done
    # An orphan site tree, backup, unit, TLS renewal or worker is also state.
    # Wildcards are confined to known CDNS product prefixes and fixed parents;
    # never inspect source contents or individual databases/keys.
    for path in \
        "$root"/etc/vps-control "$root"/etc/vps-control-* \
        "$root"/opt/vps-control "$root"/opt/vps-control-* "$root"/opt/.vps-control-releases \
        "$root"/srv/vps-control "$root"/var/lib/vps-control "$root"/var/lib/vps-control-* \
        "$root"/run/vps-control "$root"/run/vps-control-* \
        "$root"/etc/systemd/system/vps-control* "$root"/etc/systemd/system/vps-python-* \
        "$root"/etc/systemd/system/'srv-vps\x2dcontrol-'* "$root"/etc/systemd/system/srv-vps-control-* \
        "$root"/etc/systemd/system/*.wants/vps-control* "$root"/etc/systemd/system/*.wants/vps-python-* \
        "$root"/etc/systemd/system/*.requires/vps-control* \
        "$root"/etc/sysusers.d/vps-control* "$root"/etc/tmpfiles.d/vps-control* \
        "$root"/etc/nginx/sites-available/vps-site-* "$root"/etc/nginx/sites-enabled/vps-site-* \
        "$root"/etc/nginx/sites-available/vps-control-public-panel.conf "$root"/etc/nginx/sites-enabled/vps-control-public-panel.conf \
        "$root"/etc/php/8.4/fpm/pool.d/vps-site-* "$root"/run/php/vps-site-* \
        "$root"/etc/letsencrypt/renewal/vps-control-* "$root"/etc/letsencrypt/live/vps-control-* \
        "$root"/etc/letsencrypt/archive/vps-control-* \
        "$root"/etc/systemd/system/mariadb.service.d/99-vps-control-memory.conf
    do
        # The two installer entry points use an advisory lock before the final
        # preflight. It is not evidence of an installation by itself.
        [ "$path" != "$root/run/vps-control-install.lock" ] || continue
        if [ -e "$path" ] || [ -L "$path" ]; then
            printf '%s\n' partial
            return 0
        fi
    done
    # Service identities can survive an intentional rollback even if files
    # are gone. Do not print account records or inspect passwords.
    for path in "$root/etc/passwd" "$root/etc/group"; do
        if [ -f "$path" ]; then
            if awk -F: '$1 ~ /^(vps-control-[a-z0-9-]+|vps-site-[a-z0-9-]+)$/ {found=1} END {exit !found}' "$path"; then
                printf '%s\n' partial
                return 0
            else
                rc=$?
                [ "$rc" -eq 1 ] || return 2
            fi
        fi
    done
    printf '%s\n' clean
)

vps_require_fresh() (
    state=$(vps_install_state "${1:?raiz obrigatória}") || return 1
    if [ "$state" != clean ]; then
        printf '%s\n' 'Instalação anterior, parcial ou vestígio de hospedagem detectado. Preserve os dados e execute --qa-status; não execute --setup/--prepare.' >&2
        return 1
    fi
)
