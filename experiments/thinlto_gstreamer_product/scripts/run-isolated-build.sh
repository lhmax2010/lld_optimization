#!/bin/bash
set -eu
attempt_dir=$(cd -- "$(dirname -- "$0")/.." && pwd)
# Kernel binfmt registration belongs to this user namespace, never to the host.
mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc
printf 'ISOLATION uid=%s userns=%s mntns=%s\n' "$(id -u)" "$(readlink /proc/self/ns/user)" "$(readlink /proc/self/ns/mnt)"
cat /proc/self/uid_map
if [ "${1:-}" = --experiment-gbs ]; then
    shift
    cd "$attempt_dir"
    /usr/bin/python3 "$attempt_dir/scripts/register-snapshot-binfmt.py"
    exec /usr/bin/time -v -o "$attempt_dir/logs/build-resources.txt" \
      /usr/bin/strace -f -s 65536 -e trace=execve -o "$attempt_dir/logs/execve.log" \
      /usr/bin/python3 "$attempt_dir/scripts/gbs-entry.py" "$@"
fi
if [ "${1:-}" = --experiment-inspect ]; then
    /usr/bin/python3 "$attempt_dir/scripts/register-snapshot-binfmt.py"
    /usr/lib/build/initvm.x86_64
    exec /usr/bin/python3 "$attempt_dir/scripts/collect_in_root.py"
fi
if [ "${1:-}" = --experiment-diagnose ]; then
    /usr/lib/build/initvm.x86_64
    mount -t proc proc "$attempt_dir/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0/proc"
    exec /usr/bin/python3 "$attempt_dir/scripts/diagnose_link.py"
fi
if [ "${1:-}" = --experiment-probe-accel ]; then
    /usr/bin/python3 "$attempt_dir/scripts/register-snapshot-binfmt.py"
    /usr/lib/build/initvm.x86_64
    cat /proc/sys/fs/binfmt_misc/arm
    exec /usr/bin/strace -f -e trace=execve -s 4096 -o "$attempt_dir/logs/acceleration-probe.strace" \
      chroot "$attempt_dir/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0" /usr/bin/armv7l-tizen-linux-gnueabi-clang --version
fi
exec /usr/bin/build "$@"
