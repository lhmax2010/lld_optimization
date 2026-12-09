#!/bin/bash
set -eu
attempt_dir=$(cd -- "$(dirname -- "$0")/.." && pwd)
exec /usr/bin/bwrap --cap-add ALL \
  --unshare-pid --unshare-ipc --unshare-uts \
  --ro-bind / / --bind "$attempt_dir" "$attempt_dir" \
  --bind "$attempt_dir/tmp" /tmp --bind "$attempt_dir/var-tmp" /var/tmp \
  --bind "$attempt_dir/run" /run \
  --ro-bind /run/systemd/resolve /run/systemd/resolve \
  --ro-bind "$attempt_dir/container-marker" /run/.containerenv \
  --bind "$attempt_dir/root-home" /root \
  --ro-bind "/home/linhao/lss/LLD_Optimization/experiments/thinlto_gstreamer_product/gbs-matched.conf" /root/.gbs.conf \
  --proc /proc --ro-bind /proc/sys /proc/sys \
  --tmpfs /proc/sys/fs/binfmt_misc --dev /dev \
  --setenv LLD_EXPERIMENT_ISOLATED 1 \
  --setenv TMPDIR "$attempt_dir/tmp" \
  --setenv PYTHONDONTWRITEBYTECODE 1 \
  /bin/bash "$attempt_dir/scripts/run-isolated-build.sh" "$@"
