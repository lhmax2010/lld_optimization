"""Compare exact published perf/bpftool ELF and debug symbol addresses."""
import collections
import hashlib
import json
import pathlib
import subprocess
import sys
import zlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from elf_audit import parse_elf  # noqa: E402

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def symbols(path):
    proc = subprocess.run(['readelf', '-Ws', str(path)], text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    source = 'UNKNOWN'
    result = collections.defaultdict(list)
    for line in proc.stdout.splitlines():
        f = line.split(maxsplit=7)
        if len(f) != 8:
            continue
        if f[3] == 'FILE':
            source = f[7]
        elif f[3] == 'FUNC':
            address, size = int(f[1], 16), int(f[2])
            if address and size:
                result[(source if f[4] == 'LOCAL' else 'GLOBAL', f[7])].append(address)
    return result

def debuglink(main, debug):
    content = main.read_bytes()
    sec = next(x for x in parse_elf(content)['sections'] if x['name'] == '.gnu_debuglink')
    raw = content[sec['offset']:sec['offset']+sec['size']]
    end = raw.index(0)
    expected = int.from_bytes(raw[(end+4)&~3:((end+4)&~3)+4], 'little')
    actual = zlib.crc32(debug.read_bytes())
    return {'name': raw[:end].decode(), 'crc32': f'{actual:08x}', 'valid': expected == actual}

records = {}
for name, rel in [('perf', 'usr/bin/perf'), ('bpftool', 'usr/sbin/bpftool')]:
    paths = {label: HERE/'debug'/f'{label}-linux-rpi'/rel for label in ('baseline','icf')}
    debugs = {label: HERE/'debug'/f'{label}-linux-rpi'/f'usr/lib/debug/{rel}.debug' for label in ('baseline','icf')}
    sym = {label: symbols(debugs[label]) for label in paths}
    common = [key for key in sym['baseline'].keys() & sym['icf'].keys()
              if len(sym['baseline'][key]) == len(sym['icf'][key]) == 1]
    by = collections.defaultdict(list)
    for key in common:
        by[sym['icf'][key][0]].append(key)
    new_groups = [keys for keys in by.values() if len(keys) > 1 and
                  len({sym['baseline'][key][0] for key in keys}) > 1]
    libbpf_keys = [key for key in common if key[0] in ('libbpf.c', 'libbpf_probes.c')]
    records[name] = {
        'main_sha256': {label: sha(path) for label,path in paths.items()},
        'debug_sha256': {label: sha(path) for label,path in debugs.items()},
        'debuglink': {label: debuglink(paths[label], debugs[label]) for label in paths},
        'common_unique_function_keys': len(common),
        'new_same_address_groups': [[{'file': key[0], 'name': key[1]} for key in keys] for keys in new_groups],
        'libbpf_related_common_functions': len(libbpf_keys),
        'new_groups_with_libbpf_related_symbol': sum(any(key in libbpf_keys for key in group) for group in new_groups),
        'text_bytes': {label: next((s['size'] for s in parse_elf(paths[label].read_bytes())['sections'] if s['name']=='.text'), 0) for label in paths},
    }
(HERE/'linux-rpi-tool-symbol-check.json').write_text(json.dumps(records,indent=2)+'\n')
print({n:{'main_equal':v['main_sha256']['baseline']==v['main_sha256']['icf'],
          'debuglink_valid':all(x['valid'] for x in v['debuglink'].values()),
          'new_groups':len(v['new_same_address_groups']),
          'libbpf_functions':v['libbpf_related_common_functions'],
          'new_libbpf_groups':v['new_groups_with_libbpf_related_symbol'],
          'text_bytes':v['text_bytes']} for n,v in records.items()})
