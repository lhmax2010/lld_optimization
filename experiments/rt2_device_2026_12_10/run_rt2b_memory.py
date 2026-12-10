#!/usr/bin/env python3
"""Three separate fixed-time private-payload smaps samples per side."""
import argparse
import csv
import hashlib
from pathlib import Path
import re
import shlex
import subprocess


FIELDS = ('Rss', 'Pss', 'Private_Dirty', 'Private_Clean', 'Shared_Clean')
HEADER = re.compile(r'^[0-9a-f]+-[0-9a-f]+ ([-rwxps]{4}) [0-9a-f]+ [0-9a-f:]+ \d+(?:\s+(.*))?$')
FIELD = re.compile(r'^([A-Za-z_]+):\s+(\d+) kB$', re.M)


def parse_smaps(text, prefix):
    totals = {k: {f: 0 for f in FIELDS} for k in ('gstreamer', 'libgcc_s', 'other')}
    current = None
    for line in text.splitlines():
        match = HEADER.match(line)
        if match:
            path = match[2] or ''
            current = ('gstreamer' if path.startswith(prefix) else
                       'libgcc_s' if path.startswith('/') and '/libgcc_s.so' in path else 'other')
            continue
        field = FIELD.match(line)
        if current and field and field[1] in FIELDS:
            totals[current][field[1]] += int(field[2])
    return totals


def sample(device, root, side, index, output):
    p = root + '/' + side
    env = ('LD_LIBRARY_PATH=' + p + '/usr/lib',
           'GST_PLUGIN_PATH_1_0=' + p + '/usr/lib/gstreamer-1.0',
           'GST_PLUGIN_SYSTEM_PATH_1_0=', 'GST_REGISTRY_1_0=' + p + '/registry.bin',
           'GST_REGISTRY_FORK=no', 'XDG_CACHE_HOME=' + p + '/cache')
    pipeline = ('taskset', '-c', '1', p + '/usr/bin/gst-launch-1.0',
                'audiotestsrc', 'is-live=true', 'num-buffers=500', 'wave=sine', '!',
                'audioconvert', '!', 'audioresample', '!', 'fakesink', 'sync=true')
    command = (f'cd {shlex.quote(p)}; export ' + ' '.join(map(shlex.quote, env)) + '; '
               + ' '.join(map(shlex.quote, pipeline)) + f' >{p}/memory-{index}.log 2>&1 & pid=$!; '
               "trap 'kill \"$pid\" 2>/dev/null; wait \"$pid\" 2>/dev/null' EXIT; "
               f"ready=0; for tick in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do grep -q 'Setting pipeline to PLAYING' {p}/memory-{index}.log && {{ ready=1; break; }}; sleep .1; done; "
               'echo RT2READY=$ready; [ "$ready" = 1 ] || exit 4; sleep 1; '
               'echo RT2PID=$pid; echo RT2STATBEFORE; cat /proc/$pid/stat; '
               'echo RT2MAPS; cat /proc/$pid/maps; echo RT2SMAPS; cat /proc/$pid/smaps; '
               'echo RT2ROLLUP; cat /proc/$pid/smaps_rollup; echo RT2STATAFTER; '
               'cat /proc/$pid/stat; wait "$pid"; rc=$?; trap - EXIT; '
               'echo RT2EXIT=$rc; echo RT2LOG; cat ' + p + f'/memory-{index}.log')
    result = subprocess.run(['sdb', '-s', device, 'shell', command],
                            capture_output=True, timeout=30)
    raw = result.stdout + b'\n@@STDERR@@\n' + result.stderr
    (output / f'memory-{side}-{index}.local.txt').write_bytes(raw)
    text = result.stdout.decode(errors='replace').replace('\r', '')
    if result.returncode or 'RT2READY=1' not in text or 'RT2EXIT=0' not in text:
        raise RuntimeError(f'memory {side} {index} failed: raw SHA256={hashlib.sha256(raw).hexdigest()}')
    for marker in ('RT2STATBEFORE', 'RT2MAPS', 'RT2SMAPS', 'RT2ROLLUP', 'RT2STATAFTER', 'RT2EXIT'):
        if marker not in text:
            raise RuntimeError(f'missing {marker} in memory {side} {index}')
    before = text.split('RT2STATBEFORE\n', 1)[1].split('\nRT2MAPS', 1)[0]
    maps = text.split('RT2MAPS\n', 1)[1].split('\nRT2SMAPS', 1)[0]
    smaps = text.split('RT2SMAPS\n', 1)[1].split('\nRT2ROLLUP', 1)[0]
    rollup = text.split('RT2ROLLUP\n', 1)[1].split('\nRT2STATAFTER', 1)[0]
    after = text.split('RT2STATAFTER\n', 1)[1].split('\nRT2EXIT=', 1)[0]
    if before.rsplit(')', 1)[1].split()[19] != after.rsplit(')', 1)[1].split()[19]:
        raise RuntimeError('PID reuse or process replacement')
    if p not in maps or p not in smaps:
        raise RuntimeError('private payload mapping missing')
    roll = {k: int(v) for k, v in FIELD.findall(rollup)}
    if any(f not in roll for f in FIELDS):
        raise RuntimeError('missing smaps_rollup field')
    categories = parse_smaps(smaps, p + '/')
    row = {'side': side, 'sample': index, 'raw_sha256': hashlib.sha256(raw).hexdigest()}
    for field in FIELDS:
        row[field.lower() + '_kib'] = roll[field]
        for name in categories:
            row[name + '_' + field.lower() + '_kib'] = categories[name][field]
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device', required=True)
    p.add_argument('--remote-dir', required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for index in range(1, 4):
        for side in ('A', 'B'):
            rows.append(sample(a.device, a.remote_dir, side, index, a.output))
            with (a.output / 'raw-memory.local.csv').open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            print(side, index, 'complete', flush=True)


if __name__ == '__main__':
    main()
