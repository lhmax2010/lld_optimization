#!/usr/bin/env python3
"""Bounded ABAB division run; raw responses stay in caller-provided local dir."""
import argparse
import csv
import hashlib
from pathlib import Path
import re
import subprocess


LINE = re.compile(r'u32_ns=([0-9.]+) s32_ns=([0-9.]+) u64_ns=([0-9.]+) '
                  r'u=(\d+) s=(\d+) q=(\d+) checksum=(\d+)')


def measure(device, remote_dir, variant, index, output, iterations, seed):
    command = (f'printf "@@PRE@@\\n"; '
               'cat /sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq; '
               'cat /sys/class/thermal/thermal_zone0/temp; cat /proc/loadavg; '
               f'timeout 15 taskset -c 1 {remote_dir}/{variant} {iterations} {seed}; '
               'result=$?; printf "@@EXIT@@%s\\n" "$result"; '
               'printf "@@POST@@\\n"; '
               'cat /sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq; '
               'cat /sys/class/thermal/thermal_zone0/temp')
    response = subprocess.run(['sdb', '-s', device, 'shell', command],
                              capture_output=True, timeout=25)
    raw = response.stdout + b'\n@@STDERR@@\n' + response.stderr
    path = output / f'{index:03d}-{variant}.local.txt'
    path.write_bytes(raw)
    text = response.stdout.decode(errors='replace').replace('\r', '')
    match = LINE.search(text)
    exit_match = re.search(r'@@EXIT@@(\d+)', text)
    pre = re.search(r'@@PRE@@\n(\d+)\n(\d+)\n([^\n]+)', text)
    post = re.search(r'@@POST@@\n(\d+)\n(\d+)', text)
    if response.returncode or not match or not exit_match or int(exit_match[1]) or not pre or not post:
        raise RuntimeError(f'run {index} {variant} failed; raw SHA256={hashlib.sha256(raw).hexdigest()}')
    return {'index': index, 'variant': variant, 'u32_ns': match[1], 's32_ns': match[2],
            'u64_ns': match[3], 'u': match[4], 's': match[5], 'q': match[6],
            'checksum': match[7], 'freq_pre_khz': pre[1], 'freq_post_khz': post[1],
            'temp_pre_millic': pre[2], 'temp_post_millic': post[2],
            'load_pre': pre[3], 'raw_sha256': hashlib.sha256(raw).hexdigest()}


def save(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device', required=True)
    p.add_argument('--remote-dir', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--pairs', type=int, default=11)
    p.add_argument('--iterations', type=int, default=1000000)
    p.add_argument('--seed', type=int, default=12345)
    a = p.parse_args()
    if not 11 <= a.pairs <= 15 or not 100000 <= a.iterations <= 5000000:
        raise SystemExit('bounded run requires 11–15 pairs and 100k–5m iterations')
    a.output.mkdir(parents=True, exist_ok=True)
    rows = []
    original = None
    for pair_name, challenger in [('S_vs_D', 'D'), ('S_vs_H', 'H')]:
        for pair in range(a.pairs):
            for variant in ('S', challenger):
                row = measure(a.device, a.remote_dir, variant, len(rows) + 1,
                              a.output, a.iterations, a.seed)
                row.update(pair_name=pair_name, pair=pair, warmup=int(pair == 0))
                identity = tuple(row[k] for k in ('u', 's', 'q', 'checksum'))
                if original is None:
                    original = identity
                elif identity != original:
                    raise RuntimeError(f'checksum mismatch at run {row["index"]}')
                rows.append(row)
                save(a.output / 'raw-runs.local.csv', rows)
                print(pair_name, pair, variant, 'complete', flush=True)


if __name__ == '__main__':
    main()
