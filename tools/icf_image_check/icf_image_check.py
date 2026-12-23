#!/usr/bin/env python3
"""Compare two verified headed Tizen image archives and audit new fold groups."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import zlib

from ehabi import compare_groups, fold_groups, function_symbols
from elf_image import Elf, METRICS, scan, sha256
from linker_identity import identify
from repository import cpio_members, rpm_payload

ARMS = ('a', 'b')
IDENTITY = ('package', 'version', 'source', 'sha256', 'machine', 'bits', 'endian',
            'debug_name', 'debug_crc32', 'build_id')
FOLD_FIELDS = ('path', 'b_address', 'names', 'a_addresses', 'b_symbol_sizes', 'symbols')
AUDIT_FIELDS = ('path', 'b_address', 'status', 'reason', 'baseline_addresses',
                'distinct_signatures', 'kinds', 'b_survivor_kind')
SUMMARY_FIELDS = ('paired', 'identical', 'changed', 'smaller_text', 'added', 'removed',
                  'a_elf_count', 'b_elf_count')
METRIC_FIELDS = [f'{side}_{field}' for side in (*ARMS, 'delta') for field in METRICS]


def write_csv(path, fields, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def pair(a, b):
    for path in sorted(a.keys() | b.keys()):
        before, after = a.get(path), b.get(path)
        row = dict(path=path, pair='PAIRED' if before and after else (
            'ADDED' if after else 'REMOVED'), package=(after or before).owner or 'UNKNOWN')
        for side, entry in zip(ARMS, (before, after)):
            if not entry:
                continue
            name, crc = entry.debuglink or ('', None)
            machine, bits, endian = entry.architecture
            values = dict(package=entry.owner, version=entry.version, source=entry.source,
                          sha256=entry.sha256, machine=machine, bits=bits, endian=endian,
                          debug_name=name, debug_crc32='' if crc is None else f'{crc:08x}',
                          build_id=entry.build_id)
            row.update({f'{side}_{field}': val for field, val in
                        (values | entry.metrics).items()})
        if before and after:
            row['same_sha256'] = before.sha256 == after.sha256
            row['same_arch'] = before.architecture == after.architecture
            row['same_package_source_version'] = bool(before.owner and before.source and
                (before.owner, before.version, before.source) == (after.owner, after.version, after.source))
            row.update({f'delta_{field}': after.metrics[field] - before.metrics[field]
                        for field in METRICS})
        yield row


def totals(rows):
    result = dict.fromkeys(SUMMARY_FIELDS + tuple(METRIC_FIELDS), 0)
    for row in rows:
        status = row['pair'].lower()
        result[status] += 1
        if status == 'paired':
            result['identical' if row['same_sha256'] else 'changed'] += 1
            result['smaller_text'] += row['delta_text_bytes'] < 0
        for side in ARMS:
            if f'{side}_sha256' in row:
                result[f'{side}_elf_count'] += 1
                for field in METRICS:
                    result[f'{side}_{field}'] += row[f'{side}_{field}']
    for field in METRICS:
        result[f'delta_{field}'] = result[f'b_{field}'] - result[f'a_{field}']
    return result


def package_rows(rows):
    """Attribute bytes to their actual owner when a paired path changes RPM."""
    groups = defaultdict(list)
    for row in rows:
        a, b = (row.get(f'{side}_package') or 'UNKNOWN' for side in ARMS)
        if row['pair'] == 'PAIRED' and a != b:
            for side, owner, state in (('a', a, 'REMOVED'), ('b', b, 'ADDED')):
                arm_row = {key: value for key, value in row.items()
                           if key.startswith(side + '_')}
                groups[owner].append(dict(arm_row, pair=state))
        else:
            groups[row['package']].append(row)
    return (dict(package=package, **totals(group))
            for package, group in sorted(groups.items()))


def debug_index(directory, entries, scratch):
    """Match debuglink names and CRC, or GNU build ID when no debuglink exists."""
    wanted = {entry.debuglink for entry in entries if entry.debuglink}
    basenames = {name for name, _ in wanted}
    build_ids = {entry.build_id for entry in entries if not entry.debuglink and entry.build_id}
    result, receipts = {}, {}
    if directory is None:
        return result, receipts
    for rpm in sorted(directory.glob('*.rpm')):
        with rpm_payload(rpm) as (_, payload):
            for path, mode, data in cpio_members(
                    payload, lambda name: name.startswith('/usr/lib/debug/') and
                    (Path(name).name in basenames or (build_ids and name.endswith('.debug')))):
                if mode != 0x8000 or not data.startswith(b'\x7fELF'):
                    continue
                dbg = Elf(data)
                key = (Path(path).name, zlib.crc32(data))
                ident = dbg.build_id()
                keys = ([key] if key in wanted else []) + ([ident] if ident in build_ids else [])
                if not keys:
                    continue
                digest = hashlib.sha256(data).hexdigest()
                saved = scratch / (digest + '.debug')
                if not saved.exists():
                    saved.write_bytes(data)
                receipts[rpm.name] = receipts.get(rpm.name) or sha256(rpm)
                for index_key in keys:
                    if index_key in result and result[index_key] != saved:
                        raise ValueError('conflicting debuginfo payloads share one identity')
                    result[index_key] = saved
    return result, receipts


def audit(rows, images, args, scratch):
    changed = [row for row in rows if row['pair'] == 'PAIRED' and not row['same_sha256']]
    debug = {}
    stats = dict(coverage=Counter(), statuses=Counter(), names=0, groups=0,
                 generic_groups=0, generic_different=0, missing=[], errors=[], inputs={})
    folds, audits = [], []
    for side in ARMS:
        debug[side], stats['inputs'][side] = debug_index(
            getattr(args, f'{side}_debug'),
            (images[side][row['path']] for row in changed), scratch)
    for row in changed:
        path = row['path']
        a, b = (images[side][path] for side in ARMS)
        debug_files = [debug[side].get(entry.debuglink or entry.build_id)
                       for side, entry in zip(ARMS, (a, b))]
        missing = [side for side, file in zip(ARMS, debug_files) if file is None]
        if missing:
            stats['coverage']['missing_debuginfo'] += 1
            stats['missing'].append(dict(path=path, missing=missing))
            continue
        if not row['same_arch']:
            stats['coverage']['architecture_changed'] += 1
            continue
        try:
            symbols = []
            for file, entry in zip(debug_files, (a, b)):
                obj = Elf(file.read_bytes())
                if (obj.machine, obj.bits, obj.endian) != entry.architecture:
                    raise ValueError('debuginfo and image ELF architectures differ')
                idx = obj.sections.get('.text', (None,))[0]
                symbols.append(function_symbols(file, args.readelf, idx))
            groups = list(fold_groups(*symbols))
        except (ValueError, struct.error, OSError, subprocess.CalledProcessError) as exc:
            stats['coverage']['symbol_read_error'] += 1
            stats['errors'].append(dict(path=path, reason=str(exc)))
            continue
        stats['coverage']['compared'] += 1
        if not groups:
            continue
        for group in groups:
            folds.append(dict(path=path, **group))
            stats['groups'] += 1
            stats['names'] += group['names']
        for result in compare_groups(groups, a.read(), b.read()):
            audits.append(dict(path=path, **result))
            stats['statuses'][result['status']] += 1
            if 'EXTAB_GENERIC' in result['kinds']:
                stats['generic_groups'] += 1
                stats['generic_different'] += result['status'] == 'DIFFERENT'
    return folds, audits, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for side in ARMS:
        for item in ('image', 'sums', 'files', 'packages'):
            parser.add_argument(f'--{side}-{item}', required=True, type=Path)
        parser.add_argument(f'--{side}-debug', type=Path, help='directory of debuginfo RPMs')
        parser.add_argument(f'--{side}-base', help='Base standard binary repo URL from build.xml')
    parser.add_argument('--scratch', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--readelf', default='llvm-readelf')
    args = parser.parse_args()
    for side in ARMS:
        debug = getattr(args, f'{side}_debug')
        if debug is not None and not debug.is_dir():
            parser.error(f'--{side}-debug is not a directory')
    args.scratch.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    summary, images = {}, {}
    with TemporaryDirectory(prefix='icf-', dir=args.scratch) as temp, ExitStack() as stack:
        work = Path(temp)
        for side in ARMS:
            space = work / side
            space.mkdir()
            inputs = [getattr(args, f'{side}_{name}') for name in ('image', 'sums', 'files', 'packages')]
            images[side], summary[side] = scan(*inputs, space, stack)
            summary[side].update({f'{name}_sha256': sha256(path) for name, path in
                                  zip(('sums', 'files', 'packages'), inputs[1:])})
        rows = list(pair(images['a'], images['b']))
        pair_fields = ['path', 'pair', 'package', 'same_sha256', 'same_arch',
                       'same_package_source_version']
        pair_fields += [f'{side}_{field}' for side in ARMS for field in IDENTITY]
        write_csv(args.output / 'pairs.csv', pair_fields + METRIC_FIELDS, rows)
        write_csv(args.output / 'package-summary.csv',
                  ['package', *SUMMARY_FIELDS, *METRIC_FIELDS],
                  package_rows(rows))
        folds, audits, stats = audit(rows, images, args, work)
        write_csv(args.output / 'folds.csv', FOLD_FIELDS, folds)
        write_csv(args.output / 'ehabi-audit.csv', AUDIT_FIELDS, audits)
    summary.update(totals(rows), audit=stats)
    write_json(args.output / 'image-summary.json', summary)
    write_json(args.output / 'linker-identity.json',
               {side: identify(getattr(args, f'{side}_base'), args.scratch / 'base-repo')
                for side in ARMS})
    print(json.dumps({field: summary[field] for field in SUMMARY_FIELDS}, sort_keys=True))
    print(json.dumps({key: stats[key] for key in ('coverage', 'groups', 'names', 'statuses',
                                                 'generic_groups', 'generic_different')},
                     sort_keys=True))


if __name__ == '__main__':
    main()
