#!/usr/bin/env python3
"""One bounded GC-vs-parent RPM check; published repository hashes are mandatory."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = ROOT / 'experiments/gc_sections_quickbuild_failure/1246354/armv7l_validation'
spec = importlib.util.spec_from_file_location('frozen_gc_scan', OLD / 'scan_components.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def main():
    meta_a = mod.primary(HERE / 'raw/baseline-unified-primary.xml.gz')
    meta_b = mod.primary(OLD / 'raw/primary.xml.gz')
    snapshot = '20261203.094314'
    destdir = HERE / 'raw/gc-baseline-rpms'
    destdir.mkdir(exist_ok=True)
    rows = []
    sources = []
    for name in mod.PACKAGES:
        a, b = meta_a[name], meta_b[name]
        url = ('https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/'
               f'tizen-unified-toolchain_{snapshot}/repos/standard/packages/{a["location"]}')
        rpm = destdir / Path(a['location']).name
        if not rpm.exists() or hashlib.sha256(rpm.read_bytes()).hexdigest() != a['sha256']:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            if len(r.content) != a['rpm_bytes'] or hashlib.sha256(r.content).hexdigest() != a['sha256']:
                raise ValueError('published SHA/size mismatch: ' + name)
            rpm.write_bytes(r.content)
        gc_rpm = OLD / 'raw/rpms/gc' / Path(b['location']).name
        if hashlib.sha256(gc_rpm.read_bytes()).hexdigest() != b['sha256']:
            raise ValueError('GC RPM SHA mismatch: ' + name)
        left = {x['path']: x for x in mod.cpio_elfs(rpm)}
        right = {x['path']: x for x in mod.cpio_elfs(gc_rpm)}
        sources.append(dict(package=name, baseline_url=url, baseline_sha256=a['sha256'], gc_sha256=b['sha256'],
                            source_rpm_equal=a['source_rpm']==b['source_rpm'], nevr_equal=a['version']==b['version'],
                            rpm_delta_bytes=b['rpm_bytes']-a['rpm_bytes']))
        for path in sorted(left.keys() | right.keys()):
            x, y = left.get(path), right.get(path)
            row=dict(package=name,path=path,paired=bool(x and y),baseline_sha256=x['sha256'] if x else '',
                     gc_sha256=y['sha256'] if y else '',same_elf_hash=bool(x and y and x['sha256']==y['sha256']),
                     same_abi=bool(x and y and all(x[k]==y[k] for k in ('soname','needed','version_needs','export_signature'))),
                     same_hardening=bool(x and y and all(x[k]==y[k] for k in ('gnu_stack_flags','wx','textrel','relro_count'))))
            for key in ('bytes','text','rodata','rel_dyn','relr_dyn','pt_load_file_bytes'):
                row['baseline_'+key]=x[key] if x else ''
                row['gc_'+key]=y[key] if y else ''
                row['delta_'+key]=y[key]-x[key] if x and y else ''
            rows.append(row)
    (HERE/'gc-rpm-sources.json').write_text(json.dumps(sources,indent=2)+'\n')
    with (HERE/'gc-rpm-elf-pairs.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f, fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps({'packages':len(sources),'paired_elf':sum(x['paired'] for x in rows),
                      'rpm_delta':sum(x['rpm_delta_bytes'] for x in sources),
                      'elf_delta':sum(x['delta_bytes'] for x in rows if x['paired'])}))

if __name__ == '__main__':
    main()
