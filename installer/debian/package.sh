#!/bin/bash
# Executar no checkout Git revisado, em diretório de saída novo.
set -Eeuo pipefail
umask 077
out=${1:?Informe um diretório novo}
mkdir -- "$out"
out=$(realpath "$out")
cd -- "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
umask 022
commit=$(git -c safe.directory="$PWD" rev-parse --verify HEAD)
git -c safe.directory="$PWD" archive "$commit" BUILD VERSION LICENSE update.sh composer.json composer.lock install.sh \
    src database agent/src installer/debian installer/templates | tar -x -C "$tmp"
cd "$tmp"
composer install --no-dev --no-plugins --no-scripts --no-interaction --prefer-dist
composer --no-plugins check-platform-reqs --no-dev
for file in agent/src/server.py src/app/Capacity.php vendor/autoload.php installer/debian/prepare_agent.py; do
    test -s "$file"
done
test -z "$(find . -type l -print -quit)"
chmod -R go-w src database agent installer vendor
printf '%s\n' "$commit" > REVISION
build=$(cat BUILD)
[[ $build =~ ^[0-9]{6}$ ]]
archive="vps-control-$build.tar.gz"
umask 077
tar -czf "$out/$archive" .
cd "$out"
sha256sum "$archive" > "$archive.sha256"
sha256sum -c "$archive.sha256"
