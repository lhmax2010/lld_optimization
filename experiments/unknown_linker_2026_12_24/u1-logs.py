#!/usr/bin/env python3
"""Index K-1 public build-log evidence only for U-1 unresolved ELFs."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
K1 = ROOT / 'experiments/link_gap_census_2026_12_23'
LOGS = runpy.run_path(str(K1 / 'k1-logs.py'))
INPUT = runpy.run_path(str(K1 / 'k1-inputs.py'))
sys.path.insert(0, str(ROOT / 'tools/icf_image_check'))
from repository import Repo

VERSION = re.compile(r'\bLLD (\d+\.\d+\.\d+)')
COPIES = re.compile(r'^(?:\+\s+)?(?:/usr/bin/)?(?:cp|install|mv)\s')
TOOLS = re.compile(
    r'(?:^\+\s*(?:export\s+)?(?:CC|CXX|LD|LDFLAGS)=|'
    r'checking.*(?:GNU ld|/ld|dynamic linker)|'
    r'(?:^|\s)(?:C|C\+\+) linker (?:for|id)|'
    r'(?:^|\s)CMAKE_(?:[A-Z]+_)?LINKER(?:[:=]|\s*=)|'
    r'(?:^|\s)(?:clang|llvm|lld|binutils)(?:-[0-9.]+|\s+[0-9]+)|'
    r'update-alternatives.*[ /]ld\b|GNU ld \(|--with-ld=|--ld-path=|'
    r'-fuse-ld=|CLANG_DEFAULT_LINKER=|^\+\s*tar\s|^\+\s*unzip\s)', re.I)


def read_rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def marker(text):
    if match := VERSION.search(text):
        version = match[1]
        if version == '22.1.8' and not re.search(r'chromium\.googlesource|prebuilt|vendor', text, re.I):
            return 'ours-LLD-22.1.8', version
        return 'other-LLD', version
    if re.search(r'\bGNU (?:ld|gold)\b', text):
        return 'GNU-ld', LOGS['version_of'](text)
    return '', ''


def evidence_log(path, trace, targets):
    log = LOGS['parse'](path, trace, targets)
    copied = []
    settings = []
    formats = defaultdict(list)
    for number, raw in trace['read_log'](path):
        line = LOGS['PREFIX'].sub('', raw, count=1).strip()
        if COPIES.search(line) and re.search(r'\.so\b|/lib\b|\.a\b', line):
            copied.append((number, line[:1200]))
        if TOOLS.search(line):
            fmt = (line.split(' -o ', 1)[0] if ' -o ' in line else line)[:220]
            records = formats[fmt]
            if len(records) < 2:
                records.append((number, line[:1200]))
        # Match quiet build systems to shipped outputs without assuming a linker.
        if match := re.search(r'\b(?:Linking (?:C(?:XX)? )?(?:shared library|executable)|SOLINK|CCLD|CXXLD|LINK)\s+([^\s]+)', line):
            base = PurePosixPath(match[1]).name
            if base in targets:
                settings.append((number, base, line[:360]))
    return log, copied, sorted(item for matches in formats.values() for item in matches), settings


def scan(rows, debug, k1_local, k1_scratch, artifacts, output):
    trace = runpy.run_path(str(k1_local.parent.parent / 'scripts/trace-linkers.py'))
    receipt_by_source = {(r['repository'], r['source_package']): r
                         for r in read_rows(k1_local / 'log-inputs.csv') if r['status'] == 'PASS'}
    wanted = defaultdict(list)
    for row in rows:
        if not marker(debug[row['path']].get('linker_string', ''))[0]:
            wanted[row['repository'], row['source_package']].append(row)
    evidence, sources, highlights = {}, [], {}
    downloads = {}
    for (repo, source), group in sorted(wanted.items()):
        if row_input := receipt_by_source.get((repo, source)):
            url = row_input['url']
            path = k1_scratch / 'logs' / repo / 'armv7l' / (row_input['log_name'] + '.txt.gz')
            if not path.is_file():
                web = Repo(INPUT['SNAPS'][repo] + 'repos/standard/packages/', artifacts / 'log-cache', downloads)
                path = web.fetch(url, row_input['sha256'])
            opener = gzip.open if path.suffix == '.gz' else open
            with opener(path, 'rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if digest != row_input['sha256']:
                raise ValueError(f'build-log hash mismatch: {source}')
            sources.append(dict(source_package=source, repository=repo, url=url, sha256=digest))
        else:
            for row in group:
                evidence[row['path']] = dict(log_status='NO_LISTED_BUILD_LOG')
            continue
        targets = {PurePosixPath(row['path']).name for row in group}
        targets |= {LOGS['normalize_dso'](t) for t in targets}
        log, copied, selectors, quiet = evidence_log(path, trace, targets)
        highlights[source] = dict(url=url, targets=sorted(targets), copies=copied,
                                  toolchain=selectors, quiet=quiet, final=log['final'])
        for row in group:
            tag, version, ref, method = LOGS['identify'](row, log, trace, url)
            numbers = [int(x) for x in re.findall(r'#L(\d+)', ref)]
            final = LOGS['final_for'](row, log)
            evidence[row['path']] = dict(log_url=url, log_sha256=digest,
                                        log_status='READ', tag=tag, version=version,
                                        references=numbers, method=method,
                                        final_lines=[x['line'] for x in final],
                                        config_lines=[x[0] for x in log['setup']])
    INPUT['save_json'](output, dict(evidence=evidence, log_receipts=sources,
                                   fetched_metadata=downloads, highlights=highlights))
    print(Counter(row['log_status'] for row in evidence.values()))
    print(Counter(row.get('tag', '') for row in evidence.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('k1_local', 'k1_scratch', 'debug', 'scratch', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    data = json.loads(args.debug.read_text())
    rows = [row for row in read_rows(args.k1_local / 'elf-evidence.csv') if row['path'] in data['elfs']]
    scan(rows, data['elfs'], args.k1_local, args.k1_scratch, args.scratch, args.output)


if __name__ == '__main__':
    main()
