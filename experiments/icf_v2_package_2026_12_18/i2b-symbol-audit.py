#!/usr/bin/env python3
"""Check symbol residency in the folded sections of the saved I-2 fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

FOLDED = {
    'arm-bl-v6.s': ('.text.4', '.text.5'),
    'arm-thunk-multipass-plt.s': tuple(f'.text.{n:02}' for n in range(3, 8)),
}
MAPPING = re.compile(r'\$(?:a|t|d)(?:\..+)?\Z')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def audit(readelf, obj, sections):
    header = subprocess.check_output([readelf, '-hW', obj], text=True)
    if not re.search(r'^\s*Type:\s+REL\b', header, re.M):
        raise ValueError('expected the relocatable test input')
    table = subprocess.check_output([readelf, '-SW', obj], text=True)
    indices = {name: int(index) for index, name in
               re.findall(r'^\s*\[\s*(\d+)\]\s+(\.\S+)\s+\S+', table, re.M)}
    syms = subprocess.check_output([readelf, '-sW', obj], text=True)
    declared = re.findall(r"Symbol table '\.symtab' contains (\d+) entries:", syms)
    entries = [line.split(maxsplit=7) for line in syms.splitlines()
               if re.match(r'^\s*\d+:', line)]
    if declared != [str(len(entries))] or not entries:
        raise ValueError('symbol table is incomplete or missing')
    rows = []
    for name in sections:
        index = indices[name]
        associated = [row for row in entries if row[6] == str(index)]
        permitted, named = [], []
        for row in associated:
            kind, bind = row[3:5]
            symbol = row[7] if len(row) == 8 else ''
            item = dict(name=symbol, type=kind, bind=bind)
            if kind == 'SECTION' or (kind == 'NOTYPE' and bind == 'LOCAL' and MAPPING.fullmatch(symbol)):
                permitted.append(item)
            else:
                named.append(item)
        rows.append(dict(section=name, index=index, permitted_symbols=permitted,
                         unexpected_symbols=named, status='FAIL' if named else 'PASS'))
    return dict(object_sha256=sha(obj), symbol_table_entries=len(entries), sections=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    readelf = a.work/'lld-build/bin/llvm-readelf'
    fixtures = a.work/'i2/diagnose'
    tests = {test: audit(readelf, fixtures/test/'I2-default/fixture', sections)
             for test, sections in FOLDED.items()}
    rows = [row for test in tests.values() for row in test['sections']]
    passed = all(row['status'] == 'PASS' for row in rows)
    result = dict(llvm_readelf_sha256=sha(readelf), inspected_sections=len(rows),
                  sections_without_named_symbols=sum(row['status'] == 'PASS' for row in rows),
                  tests=tests, status='PASS' if passed else 'FAIL')
    (a.output/'i2b-symbol-audit.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(not passed)


if __name__ == '__main__':
    main()
