#!/usr/bin/env python3
"""Analyze target-level LWE A/B from the rootless fallback build."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from analyze_lwe import SECTS, dynamic, dynsym, programs, read_sections

E = Path(__file__).resolve().parent
R = E / 'rootless'
OLD = E.parents[1] / 'experiments/relr_expansion/lwe'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inspect(stage):
    d = R / stage
    assert json.loads((d / 'exit.json').read_text())['exit_code'] == 0
    elf = d / 'liblightweight-web-engine.common-impl.so'
    assert elf.is_file()
    results = {}
    for name, arg in {
        'header': '-hW',
        'sections': '-SW', 'programs': '-lW', 'dynamic': '-dW',
        'dynsym': '--dyn-syms', 'versions': '-VW', 'unwind': '-uW',
        'attributes': '-AW', 'symbols': '-sW',
    }.items():
        p = subprocess.run(['readelf', arg, str(elf)], capture_output=True, text=True, timeout=120)
        assert p.returncode == 0, (name, p.stderr[:500])
        (d / (name + '.txt')).write_text(p.stdout)
        results[name] = p.stdout
    commands = (d / 'target-commands.txt').read_text().splitlines()
    helper_names = sorted(set(re.findall(r'OUTLINED_FUNCTION_[A-Za-z0-9_.$]+', results['symbols'])))
    helper_symbols = re.findall(r'^\s*\d+:\s+[0-9a-fA-F]+\s+\d+\s+FUNC\s+LOCAL\s+DEFAULT\s+\S+\s+OUTLINED_FUNCTION_[^\s]+', results['symbols'], re.M)
    row = {
        'stage': stage, 'elf_bytes': elf.stat().st_size, 'elf_sha256': sha(elf),
        'elf_header': {key: re.search(r'^\s*' + re.escape(key) + r':\s*(.*)$', results['header'], re.M).group(1)
                       for key in ('Class', 'Data', 'OS/ABI', 'Machine', 'Flags')},
        'sections': read_sections(results['sections']),
        'programs': programs(results['programs']),
        'dynamic': dynamic(results['dynamic']),
        'exports': dynsym(results['dynsym']),
        'symbol_version_text_sha256': hashlib.sha256(results['versions'].encode()).hexdigest(),
        'version_need_names': sorted(re.findall(r'\bName:\s+(\S+)', results['versions'])),
        'unwind_entries': len(re.findall(r'^0x[0-9a-fA-F]+ <', results['unwind'], re.M)),
        'helper_names': helper_names,
        'unique_helper_name_count': len(helper_names),
        'helper_symbol_count': len(helper_symbols),
        'compile_commands': sum('starfish_object_library.dir/' in c and ' -c ' in c for c in commands),
        'outline_compile_commands': sum('starfish_object_library.dir/' in c and ' -c ' in c and ' -moutline' in c for c in commands),
        'link_commands': [c for c in commands if 'liblightweight-web-engine.common-impl.so' in c and ' -shared ' in c],
    }
    (d / 'metrics.json').write_text(json.dumps(row, indent=2) + '\n')
    return row


def main():
    a, b = (inspect(s) for s in ('baseline', 'candidate'))
    old = OLD / 'baseline/unstripped/out_tizen/build_29810086/unified_common/release/lib/liblightweight-web-engine.common-impl.so'
    comparison = {
        'prior_verified_baseline_unstripped_sha256': sha(old) if old.is_file() else None,
        'relinked_baseline_equals_prior': old.is_file() and sha(old) == a['elf_sha256'],
        'elf_bytes_delta': b['elf_bytes'] - a['elf_bytes'],
        'section_bytes_delta': {s: b['sections'][s] - a['sections'][s] for s in SECTS},
        'pt_load_file_bytes_delta': sum(p['filesz'] for p in b['programs'] if p['type'] == 'LOAD') - sum(p['filesz'] for p in a['programs'] if p['type'] == 'LOAD'),
        'exports_equal': a['exports'] == b['exports'],
        'soname_equal': a['dynamic']['soname'] == b['dynamic']['soname'],
        'needed_equal': a['dynamic']['needed'] == b['dynamic']['needed'],
        'elf_identity_equal': a['elf_header'] == b['elf_header'],
        'version_need_names_equal': a['version_need_names'] == b['version_need_names'],
        'load_and_stack_permissions_equal': [(p['type'], p['flags'], p['align']) for p in a['programs'] if p['type'] in ('LOAD', 'GNU_STACK')] == [(p['type'], p['flags'], p['align']) for p in b['programs'] if p['type'] in ('LOAD', 'GNU_STACK')],
        'gnu_relro_present_both': all(any(p['type'] == 'GNU_RELRO' for p in s['programs']) for s in (a, b)),
        'textrel_absent_both': all(not any('TEXTREL' in tag for tag in s['dynamic']['special_tags']) for s in (a, b)),
        'helper_symbol_count_baseline': a['helper_symbol_count'], 'helper_symbol_count_candidate': b['helper_symbol_count'],
        'compile_commands': {s['stage']: {'total': s['compile_commands'], 'outlined': s['outline_compile_commands']} for s in (a, b)},
        'rpm_result': 'UNKNOWN: package build not completed by this target-level fallback',
    }
    (R / 'comparison.json').write_text(json.dumps(comparison, indent=2) + '\n')
    print(json.dumps(comparison, indent=2))


if __name__ == '__main__':
    main()
