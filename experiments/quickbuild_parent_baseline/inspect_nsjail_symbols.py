"""Verify published nsjail debug links and compare function address aliases."""
import collections
import json
import pathlib
import subprocess
import zlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from elf_audit import parse_elf  # noqa: E402

def symbols(path):
    text = subprocess.check_output(['readelf', '-Ws', str(path)], text=True)
    result = collections.defaultdict(list)
    for line in text.splitlines():
        fields = line.split(maxsplit=7)
        if len(fields) != 8 or fields[3] != 'FUNC':
            continue
        addr, size = int(fields[1], 16), int(fields[2])
        if addr and size:
            result[fields[7]].append({'address': addr, 'size': size,
                                      'bind': fields[4], 'visibility': fields[5]})
    return result

def debuglink(label):
    main = (ROOT / 'experiments/quickbuild_image_validation/p0/samples' / label / '4710-nsjail').read_bytes()
    sec = next(x for x in parse_elf(main)['sections'] if x['name'] == '.gnu_debuglink')
    raw = main[sec['offset']:sec['offset'] + sec['size']]
    name = raw[:raw.index(0)].decode()
    off = (len(name) + 4) & ~3
    expected = int.from_bytes(raw[off:off+4], 'little')
    debuginfo = HERE / 'debug' / label / 'usr/lib/debug/usr/bin/nsjail.debug'
    actual = zlib.crc32(debuginfo.read_bytes())
    return {'filename': name, 'expected_crc32': f'{expected:08x}',
            'actual_crc32': f'{actual:08x}', 'verified': expected == actual}

data = {label: symbols(HERE / 'debug' / label / 'usr/lib/debug/usr/bin/nsjail.debug')
        for label in ('baseline', 'icf')}
unique = sorted(name for name in data['baseline'].keys() & data['icf'].keys()
                if len(data['baseline'][name]) == len(data['icf'][name]) == 1)
def aliases(names):
    by = collections.defaultdict(list)
    for name in names:
        by[data['icf'][name][0]['address']].append(name)
    return [names for names in by.values() if len(names) > 1 and
            len({data['baseline'][n][0]['address'] for n in names}) > 1]
kafel = [n for n in unique if n.startswith(('kafel_', 'policy_', 'compile_policy', 'lookup_policy'))]
result = {'debuglink': {l: debuglink(l) for l in data},
          'unique_function_names_both': len(unique),
          'new_alias_groups_all': aliases(unique),
          'kafel_related_function_names': len(kafel),
          'new_alias_groups_kafel_related': aliases(kafel),
          'scope': 'published nsjail debuginfo; prefix-based kafel-related symbol sample, not complete archive member attribution'}
(HERE / 'nsjail-symbol-check.json').write_text(json.dumps(result, indent=2) + '\n')
print('debuglink', {k: v['verified'] for k, v in result['debuglink'].items()},
      'all new groups', len(result['new_alias_groups_all']),
      'kafel-related names', len(kafel),
      'new kafel groups', len(result['new_alias_groups_kafel_related']))
