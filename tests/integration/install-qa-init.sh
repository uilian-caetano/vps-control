#!/bin/sh
# Disposable CI only, prior to systemd PID 1. Never change host mounts.
set -eu
[ "$$" = 1 ] && [ "$(id -u)" = 0 ] && [ -f /.dockerenv ] && [ "${container:-}" = docker ] || exit 1
set -- /sys/class/net/*
[ "$#" = 1 ] && [ "$1" = /sys/class/net/lo ] || exit 1
[ "$(findmnt -n -o TARGET --target /run)" = /run ]
[ "$(findmnt -n -o FSTYPE --target /run)" = tmpfs ]
# Detach from any shared peer group before marking this container-local
# tmpfs shared, so child mount namespaces can propagate credentials locally.
mount --make-private /run
mount --make-shared /run
[ "$(findmnt -n -o PROPAGATION --target /run)" = shared ]
exec /sbin/init
