"""Generate presentation tables from immutable inventory and paired CSV evidence."""
import csv
import gzip
import hashlib
import json
import pathlib

O = pathlib.Path(__file__).resolve().parents[1]
OLD = O.parents[1] / 'guarded_relr_image_validation' / '1245047'
summary = json.loads((O / 'comparison-summary.json').read_text())
boot = json.load(gzip.open(O / 'boot-details.json.gz', 'rt'))
boot += [dict(x, label='relr') for x in json.load(gzip.open(OLD / 'boot-details.json.gz', 'rt')) if x['label'] == 'candidate']
records = {}
for label in ('baseline', 'icf', 'relr'):
    group = [x for x in boot if x['label'] == label]
    runtime = summary[label]
    records[label] = {
        'runtime_unique_elf_count': runtime['elf_count'], 'boot_elf_copies': len(group),
        'all_elf_copies': runtime['elf_count'] + len(group),
        'boot_elf_bytes': sum(x['size'] for x in group),
        'all_elf_bytes': runtime['elf_bytes'] + sum(x['size'] for x in group),
        'boot_dynamic_relocation_bytes': sum(x['dynamic_relocation_bytes'] for x in group),
        'all_dynamic_relocation_bytes': runtime['dynamic_relocation_bytes'] + sum(x['dynamic_relocation_bytes'] for x in group),
        'boot_relr_copies': sum(bool(x['relr']) for x in group),
        'all_relr_copies': runtime['relr_elf_count'] + sum(bool(x['relr']) for x in group),
        'boot_format_issues': sum(bool(x['relr_format_issues']) for x in group),
    }
(O / 'all-image-summary.json').write_text(json.dumps(records, indent=2) + '\n')

def loadpairs(label):
    with (O / f'{label}-elf-pairs.csv').open(newline='') as inp:
        return list(csv.DictReader(inp))

lines = ['# Paired ELF improvements and regressions', '',
         'Values are measured across different Base snapshots and therefore are observational, not pure causal estimates.',
         'Runtime rootfs includes unique ELF inode/content entries; boot copies are in all-image-summary.json.', '']
for label in ('icf', 'relr'):
    rows = loadpairs(label)
    lines += [f'## {label.upper()} versus 1246357', '']
    for heading, field, reverse in [('ELF reduction', 'delta_elf_bytes', False),
                                    ('Dynamic relocation reduction', 'delta_dynamic_relocation_bytes', False),
                                    ('ELF increase', 'delta_elf_bytes', True)]:
        selected = sorted(rows, key=lambda x: int(x[field]), reverse=reverse)
        selected = [r for r in selected if (int(r[field]) > 0 if reverse else int(r[field]) < 0)][:30]
        lines += [f'### {heading} TOP 30', '', '| Path | Package | ELF Δ B | .text Δ B | Relocations Δ B | Pair |',
                  '|---|---|---:|---:|---:|---|']
        for r in selected:
            lines.append(f"| `{r['path']}` | {r['package']} | {r['delta_elf_bytes']} | {r['delta_text']} | {r['delta_dynamic_relocation_bytes']} | {r['pair_status']} |")
        lines.append('')
(O / 'top30-improvements.md').write_text('\n'.join(lines))

files = []
for f in sorted(O.rglob('*')):
    if not f.is_file() or f.name == 'artifact-sha256.json':
        continue
    digest = hashlib.sha256()
    with f.open('rb') as inp:
        for chunk in iter(lambda: inp.read(1024 * 1024), b''):
            digest.update(chunk)
    files.append({'path': str(f.relative_to(O)), 'bytes': f.stat().st_size,
                  'sha256': digest.hexdigest()})
(O / 'artifact-sha256.json').write_text(json.dumps(files, indent=2) + '\n')
print(records)
