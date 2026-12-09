#!/usr/bin/env python3
"""Project already-paired image CSVs onto explicitly selected platform ELF.

This does not rescan images or claim that the headed RPi4 image is a TV SKU.
"""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path('/home/linhao/lss/LLD_Optimization')
SRC = ROOT / 'experiments/quickbuild_image_validation/matched_baseline_1247737'
OUT = Path(__file__).resolve().parent
PATHS = [
    '/usr/share/chromium-efl/lib/libchromium-impl.so',
    '/usr/share/chromium-efl/lib/libv8.so',
    '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so',
    '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so',
    '/usr/lib/libgstreamer-1.0.so.0.2411.0',
    '/usr/lib/libgstbase-1.0.so.0.2411.0',
    '/usr/lib/libdali3-adaptor.so.3.0.0',
    '/usr/lib/libgio-2.0.so.0.8000.5',
    '/usr/lib/libglib-2.0.so.0.8000.5',
    '/usr/lib/libavcodec.so.62.11.100',
]


def read(name):
    p = SRC / name
    with p.open(newline='') as f:
        rows = {r['path']: r for r in csv.DictReader(f) if r['path'] in PATHS}
    return rows, hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    relr, rh = read('relr-elf-pairs.csv')
    icf, ih = read('icf-elf-pairs.csv')
    g0, gh = read('g0-exposure-top30.csv')
    assert set(PATHS) <= set(relr) & set(icf), 'selected path missing in pair data'
    fields = [
        'path', 'package', 'baseline_sha256', 'pair_status',
        'baseline_elf_bytes', 'relr_delta_elf_bytes',
        'relr_delta_dynamic_relocation_bytes', 'relr_candidate_relr',
        'icf_delta_elf_bytes', 'icf_delta_text_bytes',
        'icf_delta_datarelro_bytes', 'icf_delta_pt_load_filesz_bytes',
        'g0_pss_kib', 'g0_code_rss_kib', 'g0_mapped_processes',
        'g0_matches_new_baseline', 'tv_product_identity',
    ]
    rows = []
    for path in PATHS:
        r, i, g = relr[path], icf[path], g0.get(path, {})
        assert r['baseline_sha256'] == i['baseline_sha256']
        assert r['source_equal'] == i['source_equal'] == 'True'
        rows.append(dict(zip(fields, [
            path, r['package'], r['baseline_sha256'], r['pair_status'],
            r['baseline_elf_bytes'], r['delta_elf_bytes'],
            r['delta_dynamic_relocation_bytes'], r['candidate_relr'],
            i['delta_elf_bytes'], i['delta_text'],
            i['delta_datarelro'], i['delta_pt_load_filesz_sum'],
            g.get('device_pss_kib', 'UNKNOWN'),
            g.get('device_code_rss_kib', 'UNKNOWN'),
            g.get('mapped_processes', 'UNKNOWN'),
            g.get('device_matches_new_baseline', 'UNKNOWN'),
            'UNKNOWN',
        ])))
    with (OUT / 'tv-focus-elf-pairs.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)
    (OUT / 'input-provenance.json').write_text(json.dumps({
        'source': str(SRC.relative_to(ROOT)),
        'relr_pair_sha256': rh, 'icf_pair_sha256': ih,
        'g0_projection_sha256': gh,
        'selected_paths': PATHS,
        'tv_product_identity': 'UNKNOWN: headed RPi4 toolchain image only',
    }, indent=2) + '\n')
    print('selected', len(rows))


if __name__ == '__main__':
    main()
