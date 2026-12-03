"""Read only the four published package logs relevant to Safe ICF warnings."""
import csv
import gzip
import hashlib
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
P0 = HERE.parent / 'quickbuild_image_validation' / 'p0'
rows = []
identity = {}
for label in ('baseline', 'icf'):
    for package in ('linux-rpi', 'nsjail'):
        path = P0 / 'logs' / label / f'{package}.buildlog.txt.gz'
        raw = path.read_bytes()
        identity[f'{label}/{package}'] = hashlib.sha256(raw).hexdigest()
        lines = gzip.decompress(raw).decode(errors='replace').splitlines()
        last_link = ''
        for number, line in enumerate(lines, 1):
            if '  LINK ' in line or '  LINK  ' in line or ' -o nsjail ' in line:
                last_link = line
            if '--icf=safe conservatively ignores SHT_LLVM_ADDRSIG' not in line:
                continue
            member = re.search(r'([^/ ]+\.a\([^)]*\))', line)
            rows.append({'variant': label, 'package': package, 'line': number,
                         'archive_member': member.group(1) if member else 'standalone_object',
                         'link_target_hint': last_link.split('LINK')[-1].strip() if 'LINK' in last_link else ('nsjail' if ' -o nsjail ' in last_link else 'UNKNOWN'),
                         'warning': re.sub(r'^\[\s*\d+s\]\s*', '', line)})
with (HERE / 'icf-warning-evidence.csv').open('w', newline='') as out:
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
(HERE / 'warning-input-hashes.json').write_text(json.dumps(identity, indent=2) + '\n')
print('warnings:', len(rows), 'by package:', {p: sum(r['package'] == p for r in rows) for p in ('linux-rpi', 'nsjail')})
