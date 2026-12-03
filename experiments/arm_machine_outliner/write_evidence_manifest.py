#!/usr/bin/env python3
"""Hash selected immutable inputs and retained A/B evidence."""
import hashlib
import json
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
R = E / 'rootless'
paths = [
    W / 'experiments/relr_expansion/inputs/lightweight-web-engine-1.5.11-1.src.rpm',
    W / 'experiments/relr_expansion/lwe/evidence/dependency-content-verification.json',
    W / 'experiments/relr_expansion/lwe/baseline/tool-identities.json',
    W / 'experiments/relr_expansion/lwe/baseline/logs/build.log',
    W / 'experiments/relr_expansion/lwe/baseline/unstripped/out_tizen/build_29810086/unified_common/release/lib/liblightweight-web-engine.common-impl.so',
    W / 'experiments/relr_expansion/lwe/baseline/liblightweight-web-engine.common-impl.so',
    W / 'gbs_lld.conf',
    E / 'candidate.diff', E / 'source-diff-verification.json',
    E / 'prior_evidence/dependency-content-verification.json',
    E / 'prior_evidence/tool-identities.json',
    E / 'prior_evidence/gbs-build-flags.txt',
    E / 'baseline_run/input-manifest.json', E / 'candidate_run/input-manifest.json',
    R / 'prior-build-graph-identity.json', R / 'build-graph-diff.json',
    R / 'comparison.json', R / 'relocation-types.json', R / 'compile-duration-summary.json',
    R / 'object-compile-durations.csv', R / 'runtime/result.json',
]
for stage in ('baseline', 'candidate'):
    d = R / stage
    for name in ('argv.json', 'build.log', 'exit.json', 'resources.txt', 'elf.json',
                 'liblightweight-web-engine.common-impl.so', 'packaged-like.so',
                 'strip-result.json', 'build.ninja', 'CMakeCache.txt',
                 'starfish.shared_library.rsp', 'target-commands.txt', 'target-commands.txt.gz',
                 'cc1-dry-run.txt', 'cc1-dry-run.json', 'metrics.json',
                 'link-driver-dry-run.txt', 'link-driver-dry-run.json',
                 'outlined-calls.json', 'sections.txt', 'programs.txt',
                 'dynamic.txt', 'dynsym.txt', 'versions.txt', 'unwind.txt',
                 'attributes.txt', 'symbols.txt', 'relocations.txt',
                 'unwind.txt.gz', 'symbols.txt.gz', 'relocations.txt.gz'):
        p = d / name
        if p.is_file():
            paths.append(p)
for name in ('ehabi-helper-coverage.json', 'cantunwind-helper-calls.json',
             'relink-execve.log', 'relink-verification.json', '.ninja_log'):
    p = R / 'candidate' / name
    if p.is_file():
        paths.append(p)
for p in sorted((R / 'runtime').glob('*/run-*.log')):
    paths.append(p)
for stage in ('baseline', 'candidate'):
    d = R / ('package_' + stage)
    for name in ('prep-argv.json', 'prep-exit.json', 'prep.log',
                 'full-argv.json', 'full-exit.json', 'full.log', 'warnings.txt'):
        p = d / name
        if p.is_file():
            paths.append(p)
    for p in sorted((d / 'rpmbuild/RPMS/armv7l').glob('*.rpm')):
        paths.append(p)
for name in ('comparison.json', 'paired-comparison.json', 'paired-package-sizes.csv',
             'target-xz5-comparison.json', 'baseline-rpm-dump.txt',
             'candidate-rpm-dump.txt', 'paired-baseline-rpm-dump.txt',
             'paired-candidate-rpm-dump.txt',
             'paired-baseline-requires.txt', 'paired-candidate-requires.txt',
             'paired-baseline-provides.txt', 'paired-candidate-provides.txt'):
    p = R / 'rpm_analysis' / name
    if p.is_file():
        paths.append(p)
rows = []
for p in paths:
    assert p.is_file(), p
    with p.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    rows.append({'path': str(p.relative_to(W)), 'bytes': p.stat().st_size,
                 'sha256': digest})
(E / 'EVIDENCE_SHA256.json').write_text(json.dumps(rows, indent=2) + '\n')
print('hashed', len(rows), 'files')
