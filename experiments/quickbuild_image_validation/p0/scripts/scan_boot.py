"""Scan only the two new image archives' initramfs, reusing frozen Phase 4A parser."""
import csv
import gzip
import hashlib
import json
import pathlib
import sys
import tarfile

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parents[1] / 'guarded_relr_image_validation' / '1245047' / 'scripts'))
from inventory import enrich, parse_elf  # noqa: E402

SNAPS = {'baseline': '20261202.093440', 'icf': '20261202.093331'}
rows, details, status = [], [], []
for label, snap in SNAPS.items():
    archive = HERE / 'downloads' / f'tizen-unified-toolchain_{snap}_tizen-headed-armv7l.tar.gz'
    with tarfile.open(archive, 'r|gz') as tar:
        for member in tar:
            if member.name not in ('ramdisk.img', 'ramdisk-recovery.img'):
                continue
            raw = tar.extractfile(member).read()
            item = {'label': label, 'image': member.name, 'compressed_bytes': len(raw),
                    'sha256': hashlib.sha256(raw).hexdigest()}
            status.append(item)
            try:
                if raw[:2] != b'\x1f\x8b':
                    raise ValueError('unsupported initramfs compression')
                buf = gzip.decompress(raw)
                item['uncompressed_cpio_bytes'] = len(buf)
                pos = 0
                while pos + 110 <= len(buf):
                    hdr = buf[pos:pos+110]
                    if hdr[:6] not in (b'070701', b'070702'):
                        raise ValueError('unsupported cpio header')
                    fields = [int(hdr[6+i*8:14+i*8], 16) for i in range(13)]
                    inode, mode, size, namesize = fields[0], fields[1], fields[6], fields[11]
                    name = buf[pos+110:pos+110+namesize].rstrip(b'\0').decode()
                    pos = (pos+110+namesize+3) & ~3
                    if name == 'TRAILER!!!':
                        break
                    payload = buf[pos:pos+size]
                    if len(payload) != size:
                        raise ValueError('truncated cpio entry')
                    pos = (pos+size+3) & ~3
                    if mode & 0xf000 != 0x8000 or payload[:4] != b'\x7fELF':
                        continue
                    elf = enrich(payload, parse_elf(payload))
                    elf.update(label=label, image=member.name, path=name, inode=inode)
                    details.append(elf)
                    rows.append({k: elf.get(k) for k in ('label', 'image', 'path', 'inode', 'size', 'sha256',
                                  'machine', 'elf_class', 'relr', 'relative_relocations',
                                  'decoded_relr_targets', 'dynamic_relocation_bytes', 'relr_format_status')})
                item['status'] = 'PASS'
                item['elf_count'] = sum(r['label'] == label and r['image'] == member.name for r in rows)
            except Exception as exc:
                item['status'] = 'BLOCKED'
                item['error'] = str(exc)
with (HERE / 'boot-elf-inventory.csv').open('w', newline='') as out:
    writer = csv.DictWriter(out, fieldnames=list(rows[0]) if rows else [])
    if rows:
        writer.writeheader()
        writer.writerows(rows)
with gzip.open(HERE / 'boot-details.json.gz', 'wt') as out:
    json.dump(details, out)
(HERE / 'boot-scan-summary.json').write_text(json.dumps(status, indent=2))
print([{k: v for k, v in item.items() if k != 'sha256'} for item in status])
