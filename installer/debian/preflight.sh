#!/bin/sh
set -eu

LC_ALL=C
export LC_ALL

usage() {
    printf '%s\n' 'Uso: sh installer/debian/preflight.sh [--inspect | --dry-run]'
    printf '%s\n' '  --inspect   Verifica o ambiente Debian (padrão).'
    printf '%s\n' '  --dry-run   Verifica o ambiente e lista os pacotes planejados para o perfil Lite.'
    printf '%s\n' '  --help      Exibe esta ajuda.'
}

report() {
    printf '%s %s\n' "$1" "$2"
}

block() {
    report ERRO "$1"
    blocked=1
}

read_setting() {
    awk -F= -v name="$1" '$1 == name {
        value = substr($0, length(name) + 2)
        sub(/^"/, "", value)
        sub(/"$/, "", value)
        print value
        exit
    }' /etc/os-release
}

check_storage() {
    if ! storage=$(df --output=avail,iavail -k / 2>/dev/null); then
        block 'Não foi possível consultar espaço e inodes da partição raiz.'
        return
    fi

    available_kib=$(printf '%s\n' "$storage" | awk 'NR == 2 { print $1 }')
    available_inodes=$(printf '%s\n' "$storage" | awk 'NR == 2 { print $2 }')
    case "$available_kib:$available_inodes" in
        :*|*:|*[!0-9:]*)
            block 'A partição raiz não informou espaço ou inodes disponíveis.'
            return
            ;;
    esac

    report OK "Raiz: $available_kib KiB e $available_inodes inodes livres."
    if [ "$available_kib" -lt 2097152 ] || [ "$available_inodes" -lt 4096 ]; then
        block 'Reserve pelo menos 2 GiB e 4096 inodes livres para o perfil Lite.'
    fi
}

check_ports() {
    if ! listeners=$(ss -H -lnt 2>/dev/null); then
        block 'Não foi possível consultar as portas TCP locais.'
        return
    fi

    for port in 80 443; do
        if printf '%s\n' "$listeners" | awk -v port="$port" '
            $4 ~ (":" port "$") { present = 1 }
            END { exit !present }
        '; then
            block "Porta TCP $port em escuta; revise o serviço existente antes de instalar."
        else
            report OK "Porta TCP $port sem escuta no momento da inspeção."
        fi
    done
}

check_packages() {
    for package in nginx php8.4-fpm php8.4-sqlite3 python3; do
        installed=$(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null || :)
        if [ "$mode" = dry-run ]; then
            if ! policy=$(apt-cache -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= policy "$package"); then
                block "Falha ao consultar o índice local para $package."
                continue
            fi
            candidate=$(printf '%s\n' "$policy" | awk '$1 == "Candidate:" { print $2; exit }')
            case "$candidate" in
                ''|'(none)') block "Sem versão candidata no índice APT local para $package." ;;
                *) report PLANO "$package · candidato: $candidate · instalado: ${installed:-não}" ;;
            esac
        elif [ "$installed" = installed ]; then
            report INFO "Pacote existente: $package."
        fi
    done
}

mode=inspect
case "$#:${1-}" in
    0:) ;;
    1:--inspect) ;;
    1:--dry-run) mode=dry-run ;;
    1:--help|1:-h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

if [ "$(uname -s)" != Linux ] || [ ! -r /etc/os-release ]; then
    report ERRO 'A inspeção requer Debian 13 com /etc/os-release.'
    exit 1
fi

for command in awk df dpkg dpkg-query getent nproc ss timeout; do
    if ! command -v "$command" >/dev/null 2>&1; then
        report ERRO "Comando obrigatório ausente: $command."
        exit 1
    fi
done
if [ "$mode" = dry-run ] && ! command -v apt-cache >/dev/null 2>&1; then
    report ERRO 'Comando obrigatório para o dry-run ausente: apt-cache.'
    exit 1
fi

distribution=$(read_setting ID)
version=$(read_setting VERSION_ID)
if [ "$distribution" != debian ] || [ "$version" != 13 ]; then
    report ERRO 'Esta versão da inspeção suporta apenas Debian 13.'
    exit 1
fi

architecture=$(dpkg --print-architecture)
case "$architecture" in
    amd64|arm64) report OK "Debian 13 · $architecture · $(nproc) CPUs disponíveis." ;;
    *) report ERRO "Arquitetura fora do escopo inicial: $architecture."; exit 1 ;;
esac

blocked=0
if [ -r /proc/meminfo ]; then
    memory_kib=$(awk '$1 == "MemTotal:" { print $2; exit }' /proc/meminfo)
    swap_kib=$(awk '$1 == "SwapTotal:" { print $2; exit }' /proc/meminfo)
    case "$memory_kib:$swap_kib" in
        :*|*:|*[!0-9:]*) block 'A leitura de RAM e swap está incompleta.' ;;
        *)
            report OK "Memória detectada: $memory_kib KiB de RAM e $swap_kib KiB de swap."
            if [ "$memory_kib" -lt 921600 ]; then
                block 'RAM detectada abaixo do piso de 900 MiB para o perfil Lite.'
            fi
            if [ "$swap_kib" -eq 0 ]; then
                report AVISO 'Nenhuma área de swap ativa.'
            fi
            ;;
    esac
else
    block 'Não foi possível ler /proc/meminfo.'
fi

check_storage
check_ports

if [ -e /etc/vps-control ] || [ -L /etc/vps-control ] ||
    [ -e /opt/vps-control ] || [ -L /opt/vps-control ] ||
    [ -e /var/lib/vps-control ] || [ -L /var/lib/vps-control ]; then
    block 'Foram encontrados caminhos de uma instalação anterior; revise o estado antes de continuar.'
fi

if timeout 5s getent ahosts deb.debian.org >/dev/null 2>&1; then
    report OK 'Resolução DNS para deb.debian.org disponível.'
else
    report AVISO 'Não foi possível confirmar resolução DNS para deb.debian.org.'
fi

check_packages

if [ "$blocked" -eq 0 ]; then
    report OK 'Inspeção concluída sem bloqueios detectados.'
else
    report ERRO 'Inspeção concluída com bloqueios.'
fi
exit "$blocked"
