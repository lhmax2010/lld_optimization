#!/usr/bin/env python3
"""Static A/B summary for the GStreamer Core hardware-divide relink."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess


def readelf(path, *args):
    return subprocess.check_output(['readelf', *args, str(path)], text=True)


def snapshot(path):
    sections = {}
    for line in readelf(path, '-SW').splitlines():
        match = re.match(r'^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s', line)
        if match:
            sections[match.group(1)] = int(match.group(2), 16)
    segments = []
    for line in readelf(path, '-lW').splitlines():
        parts = line.split()
        if parts and parts[0] in ('LOAD', 'GNU_RELRO', 'GNU_STACK'):
            segments.append({'type': parts[0], 'file_bytes': int(parts[4], 16),
                             'mem_bytes': int(parts[5], 16), 'flags': ''.join(parts[6:-1]),
                             'align': parts[-1]})
    dynamic = readelf(path, '-dW')
    needed = re.findall(r'\(NEEDED\).*?\[([^]]+)\]', dynamic)
    soname = re.findall(r'\(SONAME\).*?\[([^]]+)\]', dynamic)
    symbols = []
    for line in readelf(path, '--dyn-syms', '-W').splitlines():
        match = re.match(r'^\s*\d+:\s+[0-9a-fA-F]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(\S*)', line)
        if match:
            symbols.append(list(match.groups()))
    relocations = Counter(re.findall(r'\bR_ARM_[A-Z0-9_]+\b', readelf(path, '-rW')))
    unwind = subprocess.run(['readelf', '--unwind', str(path)],capture_output=True,text=True)
    return {'bytes': path.stat().st_size,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'sections': sections, 'segments': segments, 'needed': needed,
            'soname': soname, 'dynamic_symbols': sorted(symbols),
            'versions_sha256': hashlib.sha256(readelf(path, '-VW').encode()).hexdigest(),
            'relocations': dict(relocations), 'ehabi_parse_exit': unwind.returncode,
            'textrel': '(TEXTREL)' in dynamic or 'TEXTREL' in re.findall(r'\(FLAGS\).*', dynamic),
            'wx_load': any(s['type'] == 'LOAD' and 'W' in s['flags'] and 'E' in s['flags'] for s in segments)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    a, b = snapshot(args.baseline), snapshot(args.candidate)
    metrics = {'elf_bytes': [a['bytes'], b['bytes']],
               'pt_load_file_bytes': [sum(s['file_bytes'] for s in x['segments'] if s['type'] == 'LOAD') for x in (a,b)],
               'pt_load_mem_bytes': [sum(s['mem_bytes'] for s in x['segments'] if s['type'] == 'LOAD') for x in (a,b)],
               'pt_relro_file_bytes': [sum(s['file_bytes'] for s in x['segments'] if s['type'] == 'GNU_RELRO') for x in (a,b)],
               'pt_relro_mem_bytes': [sum(s['mem_bytes'] for s in x['segments'] if s['type'] == 'GNU_RELRO') for x in (a,b)]}
    for section in ('.text', '.rodata', '.ARM.exidx', '.data.rel.ro', '.dynsym', '.dynstr', '.rel.dyn'):
        metrics[section] = [a['sections'].get(section, 0), b['sections'].get(section, 0)]
    result = {'scope': 'one-object codegen replacement in exact GStreamer Core link input graph',
              'metrics': {key: {'baseline': v[0], 'candidate': v[1], 'delta': v[1]-v[0]} for key,v in metrics.items()},
              'checks': {'soname_equal': a['soname'] == b['soname'],
                         'needed_equal': a['needed'] == b['needed'],
                         'dynamic_symbols_equal': a['dynamic_symbols'] == b['dynamic_symbols'],
                         'symbol_versions_equal': a['versions_sha256'] == b['versions_sha256'],
                         'relocation_types_counts_equal': a['relocations'] == b['relocations'],
                         'ehabi_format_parses': a['ehabi_parse_exit'] == b['ehabi_parse_exit'] == 0,
                         'load_permissions_equal': [s['flags'] for s in a['segments'] if s['type'] == 'LOAD'] == [s['flags'] for s in b['segments'] if s['type'] == 'LOAD'],
                         'new_wx_load': b['wx_load'] and not a['wx_load'],
                         'new_textrel': b['textrel'] and not a['textrel']},
              'hashes': {'baseline': a['sha256'], 'candidate': b['sha256']},
              'limits': 'No RPM size, device ISA fleet, runtime, EHABI semantics or performance claim.'}
    args.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'metrics':result['metrics'],'checks':result['checks']},indent=2,sort_keys=True))


if __name__ == '__main__':
    main()
