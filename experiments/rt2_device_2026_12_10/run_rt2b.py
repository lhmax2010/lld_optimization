#!/usr/bin/env python3
"""Run bounded paired private GStreamer payloads; raw responses stay local."""
import argparse
import csv
import hashlib
from pathlib import Path
import re
import shlex
import subprocess


def call(device, root, side, workload, index, output):
    p = root + '/' + side
    env = ('LD_LIBRARY_PATH=' + p + '/usr/lib',
           'GST_PLUGIN_PATH_1_0=' + p + '/usr/lib/gstreamer-1.0',
           'GST_PLUGIN_SYSTEM_PATH_1_0=',
           'GST_REGISTRY_1_0=' + p + '/registry.bin',
           'GST_REGISTRY_FORK=no', 'XDG_CACHE_HOME=' + p + '/cache')
    if workload == 'wav':
        pipeline = ('filesrc', 'location=' + root + '/input.wav', '!', 'wavparse',
                    '!', 'audioconvert', '!', 'audioresample', '!',
                    'audio/x-raw,format=S16LE,rate=44100,channels=1', '!',
                    'filesink', 'sync=false', 'location=' + p + '/output.s16le')
    else:
        pipeline = ('audiotestsrc', 'num-buffers=10000', 'wave=sine', '!',
                    'audioconvert', '!', 'audioresample', '!',
                    'audio/x-raw,format=S16LE,rate=44100,channels=1', '!',
                    'fakesink', 'sync=false')
    argv = ('/usr/bin/time', '-p', 'timeout', '30', 'taskset', '-c', '1',
            p + '/usr/bin/gst-launch-1.0', '-q', *pipeline)
    command = (f'cd {shlex.quote(p)}; export ' + ' '.join(map(shlex.quote, env)) + '; '
               'echo RT2PRE; cat /sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq; '
               'cat /sys/class/thermal/thermal_zone0/temp; cat /proc/loadavg; '
               + ' '.join(map(shlex.quote, argv)) + '; rc=$?; echo RT2EXIT=$rc; '
               'echo RT2POST; cat /sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq; '
               'cat /sys/class/thermal/thermal_zone0/temp')
    result = subprocess.run(['sdb', '-s', device, 'shell', command],
                            capture_output=True, timeout=45)
    raw = result.stdout + b'\n@@STDERR@@\n' + result.stderr
    (output / f'{index:03d}-{side}-{workload}.local.txt').write_bytes(raw)
    data = result.stdout.decode(errors='replace').replace('\r', '')
    timings = re.search(r'real ([0-9.]+)\nuser ([0-9.]+)\nsys ([0-9.]+)', data)
    pre = re.search(r'RT2PRE\n(\d+)\n(\d+)\n([^\n]+)', data)
    post = re.search(r'RT2POST\n(\d+)\n(\d+)', data)
    exitcode = re.search(r'RT2EXIT=(\d+)', data)
    if result.returncode or not timings or not pre or not post or not exitcode or int(exitcode[1]):
        raise RuntimeError(f'{workload} {side} run {index} failed: raw SHA256={hashlib.sha256(raw).hexdigest()}')
    return {'index': index, 'workload': workload, 'variant': side,
            'real_s': timings[1], 'user_s': timings[2], 'sys_s': timings[3],
            'freq_pre_khz': pre[1], 'freq_post_khz': post[1],
            'temp_pre_millic': pre[2], 'temp_post_millic': post[2],
            'load_pre': pre[3], 'raw_sha256': hashlib.sha256(raw).hexdigest()}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device', required=True)
    p.add_argument('--remote-dir', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--pairs', type=int, default=11)
    a = p.parse_args()
    if not 11 <= a.pairs <= 15:
        raise SystemExit('11–15 pairs including warmup required')
    a.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for workload in ('wav', 'compute'):
        for pair in range(a.pairs):
            for side in ('A', 'B'):
                row = call(a.device, a.remote_dir, side, workload, len(rows) + 1, a.output)
                row.update(pair=pair, warmup=int(pair == 0))
                rows.append(row)
                with (a.output / 'raw-runs.local.csv').open('w', newline='') as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
                print(workload, pair, side, 'complete', flush=True)


if __name__ == '__main__':
    main()
