#!/usr/bin/env python3
"""Recover image-overlay owners only when the published RPM bytes match."""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
from pathlib import Path
import runpy
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
inputs = runpy.run_path(str(HERE / 'k1-inputs.py'))
from elf_image import manifests
from repository import Repo, cpio_members, rpm_payload

APP = 'org.tizen.homescreen'
TPK = '/usr/apps/.preload-tpk/org.tizen.homescreen-1.0.0.tpk'
MOVED = {
    '/usr/apps/org.tizen.powerkey-syspopup/bin/powerkey-popup':
        '/usr/apps/org.tizen.powerkey-syspopup/bin/powerkey-popup.common',
    '/usr/apps/org.tizen.system-syspopup/bin/system-syspopup':
        '/usr/apps/org.tizen.system-syspopup/bin/system-syspopup.common',
    '/usr/bin/fota_gui': '/usr/bin/fota_gui_common',
    '/usr/bin/rw-update-ani': '/usr/bin/rw-update-ani-common',
    '/usr/bin/sysapp-launcher': '/usr/bin/sysapp-launcher.common',
    '/usr/bin/system-recovery_gui': '/usr/bin/recovery_gui_common',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('work', 'local'):
        parser.add_argument(f'--{key}', type=Path, required=True)
    args = parser.parse_args()
    work, local = args.work.resolve(), args.local.resolve()
    index = local / 'elf-index.csv'
    with index.open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    if not (local / 'elf-index-before-overlays.csv').exists():
        inputs['save_csv'](local / 'elf-index-before-overlays.csv', rows)
    image = work / 'images' / inputs['IMAGE_NAME']
    owner, installed = manifests(Path(str(image) + '.files'), Path(str(image) + '.packages'))
    meta, _ = inputs['ownership'](work, set(), installed)
    suspected = defaultdict(list)
    for row in rows:
        if row['rpm']:
            continue
        path = row['path']
        member = TPK if path.startswith(f'/usr/apps/{APP}/') else MOVED.get(path)
        if member and member in owner:
            suspected[owner[member]].append((row, member))
    evidence, comparisons = {}, []
    repos = {}
    for rpm, wanted in sorted(suspected.items()):
        if len(meta[rpm]) != 1:
            continue
        pkg, = meta[rpm]
        role = pkg['repository']
        if role not in repos:
            repos[role] = Repo(inputs['SNAPS'][role] + 'repos/standard/packages/',
                               work / 'metadata', evidence)
        local_rpm = repos[role].fetch(pkg['rpm_url'], pkg['rpm_sha256'])
        wanted_files = {member for _, member in wanted}
        with rpm_payload(local_rpm) as (_, payload):
            contents = {path: data for path, mode, data in
                        cpio_members(payload, wanted_files.__contains__) if mode == 0x8000}
        for row, member in wanted:
            binary = contents.get(member)
            if member == TPK and binary is not None:
                suffix = row['path'].removeprefix(f'/usr/apps/{APP}/')
                with ZipFile(io.BytesIO(binary)) as archive:
                    name = next((n for n in archive.namelist() if n.removeprefix('./') == suffix), None)
                    binary = archive.read(name) if name else None
                member = f'{member}!/{suffix}'
            observed = hashlib.sha256(binary).hexdigest() if binary is not None else ''
            equal = observed == row['sha256']
            if equal:
                row.update(pkg, image_rpm=rpm, owner_basis='exact SHA RPM overlay member')
            comparisons.append(dict(image_path=row['path'], rpm=rpm, member=member, sha256=observed,
                                    match=equal))
    inputs['save_csv'](index, rows)
    inputs['save_json'](local/'overlay-ownership.json', dict(downloads=evidence, comparisons=comparisons))
    print('Overlay ownership:', sum(r['match'] for r in comparisons), '/', len(comparisons))


if __name__ == '__main__':
    main()
