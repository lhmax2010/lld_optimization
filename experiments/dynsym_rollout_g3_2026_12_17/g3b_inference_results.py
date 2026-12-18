#!/usr/bin/env python3
"""Verify both repetitions and all G-3b tensor byte comparisons."""
import argparse
import csv
import hashlib
import json
from itertools import product
from pathlib import Path
import re

SIDES = ('b-prime', 'c-prime')
MODES = ('backend-only', 'backend-first', 'filter-first')
TENSOR = re.compile(r'^output .+ ([0-9]+) bytes$', re.M)
FILTER = '/image/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so'
BACKEND = '/variant/usr/lib/libinference-engine-tflite.so'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser()
    for name in ('g3-summary', 'runs', 'model', 'qemu', 'probe', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    original = json.loads(a.g3_summary.read_text())
    identities = {field: sha(path.read_bytes()) for field, path in (
        ('model_sha256', a.model), ('qemu_sha256', a.qemu), ('probe_sha256', a.probe))}
    if any(original[field] != value for field, value in identities.items()):
        raise SystemExit('model, QEMU, or probe differs from G-3')

    rows, tensors = [], {}
    for side, mode, repeat in product(SIDES, MODES, (1, 2)):
        path = a.runs / side / mode / str(repeat)
        stdout, loader = (path/'stdout').read_bytes(), (path/'loader.log').read_bytes()
        exit_code = int((path/'exit-code').read_text())
        output_file = path/'inference-output.bin'
        payload = output_file.read_bytes() if output_file.is_file() else None
        size = len(payload) if payload is not None else 0
        lengths = [int(value) for value in TENSOR.findall(stdout.decode())]
        key = side, mode, repeat
        if exit_code == 0 and lengths and size and sum(lengths) == size:
            tensors[key] = payload, lengths
        rows.append(dict(
            side=side, mode=mode, repeat=repeat, exit_code=exit_code,
            entries_ok=b'EngineCommonInit PASS\n' in stdout and b'EngineCommonDestroy PASS\n' in stdout,
            backend_in_loader_trace=BACKEND.encode() in loader,
            filter_in_loader_trace=FILTER.encode() in loader,
            tensor_count=len(lengths), tensor_sizes_bytes=';'.join(map(str, lengths)),
            output_bytes=size, output_sha256=sha(payload) if payload is not None else '',
            stdout_sha256=sha(stdout), loader_log_sha256=sha(loader)))

    def same(left, right):
        return left in tensors and right in tensors and tensors[left] == tensors[right]

    comparisons = {}
    for mode in MODES:
        comparisons[mode] = {
            'b_prime_repeat_identical': same(('b-prime', mode, 1), ('b-prime', mode, 2)),
            'c_prime_repeat_identical': same(('c-prime', mode, 1), ('c-prime', mode, 2)),
            'ab_identical_both_repetitions': all(
                same(('b-prime', mode, i), ('c-prime', mode, i)) for i in (1, 2)),
        }
    all_inputs_ok = all(r['entries_ok'] and r['backend_in_loader_trace']
                        and r['filter_in_loader_trace'] == (r['mode'] != 'backend-only') for r in rows)
    result = dict(
        **identities, input_pattern='all-zero bytes in backend-provided input tensors',
        runs=len(rows), successful_runs=len(tensors), comparisons=comparisons,
        trace_gates_pass=all_inputs_ok,
        all_outputs_identical=len(tensors) == len(rows)
        and len({(p, tuple(n)) for p, n in tensors.values()}) == 1)
    result['status'] = 'PASS' if all_inputs_ok and all(
        all(row.values()) for row in comparisons.values()) else 'FAIL'
    with (a.output/'g3b-inference-trials.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (a.output/'g3b-inference-summary.json').write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
