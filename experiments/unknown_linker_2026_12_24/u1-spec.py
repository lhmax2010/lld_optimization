#!/usr/bin/env python3
"""Consult only spec members of unresolved packages' public source RPMs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import runpy
import sys

sys.dont_write_bytecode = True
BASE = runpy.run_path(str(Path(__file__).with_name('u1-debug.py')))
Repo, SNAPS = BASE['Repo'], BASE['SNAPS']
PACKAGES = {'org.tizen.tts-engine-default', 'org.tizen.stt-engine-default',
            'org.tizen.vc-engine-default', 'tts', 'stt', 'voice-control'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('k1', 'scratch', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    import csv
    with args.k1.open(newline='') as stream:
        identity = {(r['source_package'], r['version'], r['vcs']) for r in csv.DictReader(stream)
                    if r['linker_class'] == 'unknown' and r['source_package'] in PACKAGES}
    receipts = {}
    repo = Repo(SNAPS['unified'] + 'repos/standard/source/', args.scratch / 'metadata', receipts)
    eligible = [x for x in repo.packages() if (x['name'], x['version'], x['vcs']) in identity]
    def inspect(pkg):
        relevant = []
        for attempt in range(2):
            try:
                with BASE['rpm_http'](pkg['url']) as (payload, raw):
                    for member, path in BASE['members'](payload, args.scratch, (), '.spec'):
                        for n, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
                            if re.search(r'^\s*(?:Source[0-9]*:|%setup|%cmake|%make|%install|%build|%prep)|'
                                         r'\b(?:cp|install|CMAKE|fuse-ld)\b|getengine|\.so\b|prebuilt', line):
                                relevant.append(dict(member=member, line=n, text=line))
                if raw.digest.hexdigest() != pkg['sha256'] or raw.size != pkg['bytes']:
                    raise ValueError('SRPM SHA/size mismatch')
                return dict(pkg, status='CHECKED', lines=relevant)
            except (OSError, EOFError, ValueError) as error:
                if attempt:
                    return dict(pkg, status='ERROR', error=str(error))
                relevant.clear()
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(inspect, eligible))
    BASE['INPUT']['save_json'](args.output, dict(metadata=receipts, specs=results))
    print('Specs:', [(r['name'], r['status'], len(r.get('lines', ()))) for r in results])


if __name__ == '__main__':
    main()
