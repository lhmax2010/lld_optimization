"""Bounded ARMv7l RPM comparison using the frozen Phase 4A ELF parser.

Published RPM checksums are verified against repo primary metadata. Only regular
ELF payloads are read from the RPM CPIO stream; no package scripts are run.
"""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import requests

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[3]
sys.path.insert(0, str(WORKSPACE / 'experiments/guarded_relr_image_validation/1245047/scripts'))
from inventory import enrich, parse_elf  # noqa: E402

PACKAGES = ('libphonenumber', 'nsjail', 'lightweight-web-engine-profile_common',
            'enlightenment', 'libgrpc')
SNAPSHOTS = {'gc': '20261202.093300', 'reference': '20261202.093440'}
NS = {'c': 'http://linux.duke.edu/metadata/common',
      'rpm': 'http://linux.duke.edu/metadata/rpm'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def primary(path):
    root = ET.fromstring(gzip.open(path, 'rb').read())
    result = {}
    for item in root.findall('c:package', NS):
        name = item.findtext('c:name', namespaces=NS)
        arch = item.findtext('c:arch', namespaces=NS)
        if arch != 'armv7l' or name not in PACKAGES:
            continue
        v = item.find('c:version', NS)
        result[name] = {
            'version': v.get('ver') + '-' + v.get('rel'),
            'location': item.find('c:location', NS).get('href'),
            'sha256': item.findtext('c:checksum', namespaces=NS),
            'checksum_type': item.find('c:checksum', NS).get('type'),
            'source_rpm': item.findtext('c:format/rpm:sourcerpm', namespaces=NS),
            'rpm_bytes': int(item.find('c:size', NS).get('package')),
        }
    return result


def download(label, name, meta):
    snap = SNAPSHOTS[label]
    url = ('https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/'
           f'tizen-unified-toolchain_{snap}/repos/standard/packages/{meta["location"]}')
    dest = HERE / 'raw/rpms' / label / Path(meta['location']).name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and sha(dest.read_bytes()) == meta['sha256']:
        return dest, url
    response = requests.get(url, stream=True, timeout=30)
    response.raise_for_status()
    temp = dest.with_suffix(dest.suffix + '.part')
    digest = hashlib.sha256()
    count = 0
    with temp.open('wb') as out:
        for chunk in response.iter_content(1024 * 1024):
            count += len(chunk)
            if count > 15 * 1024 * 1024:
                raise ValueError(f'RPM exceeds bounded 15 MiB limit: {name}')
            digest.update(chunk)
            out.write(chunk)
    if meta['checksum_type'] != 'sha256' or digest.hexdigest() != meta['sha256'] or count != meta['rpm_bytes']:
        raise ValueError(f'published RPM checksum/size mismatch: {label} {name}')
    temp.replace(dest)
    return dest, url


def cpio_elfs(rpm):
    proc = subprocess.Popen(['rpm2cpio', str(rpm)], stdout=subprocess.PIPE)

    def read(size):
        data = proc.stdout.read(size)
        if len(data) != size:
            raise ValueError('truncated RPM CPIO stream')
        return data

    records = []
    while True:
        header = read(110)
        if header[:6] not in (b'070701', b'070702'):
            raise ValueError('unsupported RPM CPIO header')
        fields = [int(header[6 + i*8:14 + i*8], 16) for i in range(13)]
        mode, size, namesize = fields[1], fields[6], fields[11]
        if size > 150 * 1024 * 1024 or namesize > 4096:
            raise ValueError('oversize RPM CPIO member')
        name = read(namesize).rstrip(b'\0').decode(errors='replace')
        read(-(110 + namesize) % 4)
        if name == 'TRAILER!!!':
            break
        selected = mode & 0xf000 == 0x8000
        payload = read(size) if selected else None
        if not selected:
            remaining = size
            while remaining:
                chunk = read(min(remaining, 1024 * 1024))
                remaining -= len(chunk)
        read(-size % 4)
        if not selected or payload[:4] != b'\x7fELF':
            continue
        parsed = enrich(payload, parse_elf(payload))
        sections = parsed['section_sizes']
        text_section = next((section for section in parsed['sections']
                             if section['name'] == '.text'), None)
        text_bytes = (payload[text_section['offset']:text_section['offset'] + text_section['size']]
                      if text_section else b'')
        load_bytes = b''.join(payload[load['offset']:load['offset'] + load['filesz']]
                              for load in parsed['loads'])
        records.append({
            'path': '/' + name.lstrip('./'), 'sha256': sha(payload), 'bytes': len(payload),
            'text_sha256': sha(text_bytes), 'pt_load_content_sha256': sha(load_bytes),
            'machine': parsed['machine'], 'class': parsed['elf_class'],
            'text': sections.get('.text', 0), 'rodata': sections.get('.rodata', 0),
            'dynsym': sections.get('.dynsym', 0), 'dynstr': sections.get('.dynstr', 0),
            'init_array': sections.get('.init_array', 0),
            'version_need_bytes': sections.get('.gnu.version_r', 0),
            'rel_dyn': sections.get('.rel.dyn', 0), 'relr_dyn': sections.get('.relr.dyn', 0),
            'pt_load_file_bytes': parsed['load_filesz_sum'],
            'soname': parsed['soname'], 'needed': parsed['needed'],
            'version_needs': parsed['version_needs'],
            'export_signature': parsed['export_signature'],
            'gnu_stack_flags': parsed['gnu_stack_flags'], 'wx': parsed['wx'],
            'textrel': parsed['textrel'], 'relro_count': parsed['relro_count'],
        })
    proc.stdout.read()
    if proc.wait() != 0:
        raise ValueError('rpm2cpio failed')
    return records


def main():
    sources = {
        'gc': HERE / 'raw/primary.xml.gz',
        'reference': WORKSPACE / 'experiments/quickbuild_image_validation/p0/raw/baseline-unified-primary.xml.gz',
    }
    metadata = {label: primary(path) for label, path in sources.items()}
    downloaded = []
    rows = []
    for label in SNAPSHOTS:
        for name in PACKAGES:
            meta = metadata[label][name]
            rpm, url = download(label, name, meta)
            downloaded.append({'label': label, 'package': name, 'url': url, **meta})
            for elf in cpio_elfs(rpm):
                rows.append({'label': label, 'package': name, 'rpm_version': meta['version'], **elf})
    (HERE / 'rpm-downloads.json').write_text(json.dumps(downloaded, indent=2) + '\n')
    (HERE / 'component-elf-details.json').write_text(json.dumps(rows, indent=2) + '\n')
    by = {(r['label'], r['package'], r['path']): r for r in rows}
    pairs = []
    for name in PACKAGES:
        paths = sorted({r['path'] for r in rows if r['package'] == name})
        for path in paths:
            a = by.get(('reference', name, path)); b = by.get(('gc', name, path))
            row = {'package': name, 'path': path,
                   'pair_status': 'PAIRED' if a and b else ('GC_ONLY' if b else 'REFERENCE_ONLY'),
                   'source_rpm_equal': metadata['reference'][name]['source_rpm'] == metadata['gc'][name]['source_rpm'],
                   'rpm_version_equal': metadata['reference'][name]['version'] == metadata['gc'][name]['version']}
            for key in ('bytes', 'text', 'rodata', 'dynsym', 'dynstr', 'init_array',
                        'version_need_bytes', 'rel_dyn', 'relr_dyn', 'pt_load_file_bytes'):
                row['reference_' + key] = a[key] if a else ''
                row['gc_' + key] = b[key] if b else ''
                row['delta_' + key] = b[key] - a[key] if a and b else ''
            row['same_elf_hash'] = bool(a and b and a['sha256'] == b['sha256'])
            row['same_text_bytes'] = bool(a and b and a['text_sha256'] == b['text_sha256'])
            row['same_load_bytes'] = bool(a and b and
                                          a['pt_load_content_sha256'] == b['pt_load_content_sha256'])
            row['same_abi_signature'] = bool(a and b and a['soname'] == b['soname'] and
                                              a['needed'] == b['needed'] and
                                              a['version_needs'] == b['version_needs'] and
                                              a['export_signature'] == b['export_signature'])
            row['same_hardening_flags'] = bool(a and b and all(a[k] == b[k] for k in
                                                ('gnu_stack_flags', 'wx', 'textrel', 'relro_count')))
            pairs.append(row)
    with (HERE / 'component-elf-pairs.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(pairs[0]))
        writer.writeheader(); writer.writerows(pairs)
    print('RPMs', len(downloaded), 'ELFs', len(rows), 'paired', sum(x['pair_status'] == 'PAIRED' for x in pairs))


if __name__ == '__main__':
    main()
