#!/usr/bin/env python3
"""Read-only symbol-namespace screen of saved, SHA-matched rootfs ELF."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct


def namespace(name):
    if name.startswith('_ZN4absl'):
        return 'absl'
    if name.startswith('_ZN6google8protobuf'):
        return 'protobuf'
    if name.startswith('_ZN4grpc') or name.startswith('grpc_'):
        return 'grpc'
    if name.startswith('_ZN11flatbuffers'):
        return 'flatbuffers'
    return None


def owning(elf, ns):
    name = Path(elf).name.lower()
    return (ns == 'absl' and 'absl' in name or
            ns == 'protobuf' and ('protobuf' in name or 'proto' in name) or
            ns == 'grpc' and 'grpc' in name or
            ns == 'flatbuffers' and 'flatbuffers' in name)


def exports(data, rec):
    sec = rec['sections']
    dyn = next(s for s in sec if s['type'] == 11 and s['entsize'])
    poolsec = sec[dyn['link']]
    pool = data[poolsec['offset']:poolsec['offset'] + poolsec['size']]
    fmt = '<IIIBBH' if rec['elf_class'] == 32 else '<IBBHQQ'
    out = []
    for pos in range(dyn['offset'], dyn['offset'] + dyn['size'], dyn['entsize']):
        fields = struct.unpack_from(fmt, data, pos)
        if rec['elf_class'] == 32:
            off, _, _, info, other, ndx = fields
        else:
            off, info, other, ndx, _, _ = fields
        if off >= len(pool) or not ndx or other & 3 not in (0, 3):
            continue
        bind, typ = info >> 4, info & 15
        if bind not in (1, 2, 10) or typ not in (1, 2):
            continue
        name = pool[off:].split(b'\0', 1)[0].decode(errors='replace')
        if name:
            out.append((name, bind, dyn['entsize'], len(name.encode()) + 1))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--rootfs', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--ranking', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    inv = [r for r in json.load(gzip.open(a.inventory, 'rt')) if r['image'] == 'rootfs.img']
    ranked = list(csv.DictReader(a.ranking.open()))[:30]
    rows = []
    for item in ranked:
        matches = [r for r in inv if Path(r['path']).name == item['elf']]
        if len(matches) != 1:
            rows.append({'elf': item['elf'], 'status': 'AMBIGUOUS' if matches else 'MISSING'})
            continue
        rec = matches[0]
        data = (a.rootfs / rec['path'].lstrip('/')).read_bytes()
        if hashlib.sha256(data).hexdigest() != rec['sha256']:
            rows.append({'elf': item['elf'], 'status': 'SHA_MISMATCH'})
            continue
        syms = exports(data, rec)
        suspected = [(name, bind, ds, st, namespace(name)) for name, bind, ds, st in syms
                     if namespace(name) and not owning(rec['path'], namespace(name))]
        weak_cpp = [(name, ds, st) for name, bind, ds, st in syms
                    if bind == 2 and name.startswith('_Z')]
        sec = rec['section_sizes']
        rows.append({'elf': rec['path'].lstrip('/'), 'package': rec.get('package') or 'UNKNOWN',
                     'sha256': rec['sha256'], 'status': 'PASS',
                     'exported_func_object': len(syms), 'namespace_suspect_count': len(suspected),
                     'namespace_breakdown': ';'.join(f'{ns}:{sum(x[4] == ns for x in suspected)}'
                                                     for ns in ('absl', 'protobuf', 'grpc', 'flatbuffers')),
                     'suspect_dynsym_bytes': sum(x[2] for x in suspected),
                     'suspect_dynstr_bytes': sum(x[3] for x in suspected),
                     'gnu_hash_full_section_ceiling': sec.get('.gnu.hash', 0) if suspected else 0,
                     'weak_cpp_export_count': len(weak_cpp),
                     'weak_cpp_dynsym_dynstr_proxy': sum(x[1] + x[2] for x in weak_cpp),
                     'dynsym_bytes': sec.get('.dynsym', 0), 'dynstr_bytes': sec.get('.dynstr', 0)})
    with (a.out / 'top30-namespace-screen.csv').open('w', newline='') as f:
        fields = list(max(rows, key=len))
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)
    matched = [r for r in rows if r['status'] == 'PASS']
    summary = {'ranked_elf': 30, 'matched': len(matched),
               'ambiguous_or_missing': 30 - len(matched),
               'namespace_suspects': sum(r['namespace_suspect_count'] for r in matched),
               'dynsym_bytes_proxy': sum(r['suspect_dynsym_bytes'] for r in matched),
               'dynstr_bytes_proxy': sum(r['suspect_dynstr_bytes'] for r in matched),
               'gnu_hash_section_ceiling': sum(r['gnu_hash_full_section_ceiling'] for r in matched),
               'weak_cpp_exports': sum(r['weak_cpp_export_count'] for r in matched),
               'weak_cpp_dynsym_dynstr_proxy': sum(r['weak_cpp_dynsym_dynstr_proxy'] for r in matched)}
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
