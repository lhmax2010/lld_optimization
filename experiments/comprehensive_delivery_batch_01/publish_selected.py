#!/usr/bin/env python3
"""Copy an explicit, small evidence set to the research-repo checkout.

No source/build trees, RPMs or diagnostic DSOs are published by this helper.
The complete artifacts remain in the local experiment directory; hashes for
the omitted generated binaries are in the task reports/manifests.
"""
from hashlib import sha256
from pathlib import Path
from shutil import copy2

ROOT = Path('/home/linhao/lss/LLD_Optimization')
SOURCE = ROOT / 'experiments/comprehensive_delivery_batch_01'
TARGET = ROOT / 'lld_optimization_publish/experiments/comprehensive_delivery_batch_01'

FILES = [
    'REPORT.md', 'DELIVERY_NOTE.md', 'CAPABILITY_MATRIX.md',
    'DELIVERY_MATRIX.md', 'publish_selected.py',
    *('task_a_relr/' + n for n in (
        'REPORT.md', 'REVIEW_MESSAGE.txt', 'formal-relr.patch',
        'build.log', 'build-resource.txt', 'check-lld.log',
        'check-lld-resource.txt', 'check-lld.exit',
        'focused-lit.log', 'focused-lit.exit')),
    *('task_b_ehabi/' + n for n in (
        'REPORT.md', 'REVIEW_MESSAGE.txt', 'ehabi-correctness.patch',
        'build.log', 'build-resource.txt', 'build-j4-resource.txt',
        'focused-lit.log', 'focused-lit.exit', 'check-lld.log',
        'check-lld-resource.txt', 'check-lld.exit',
        'check-lld-rerun.log', 'check-lld-rerun-resource.txt',
        'check-lld-rerun.exit')),
    *('task_c_thinlto/' + n for n in (
        'REPORT.md', 'ABI_RISK_LEDGER.md', 'BUILDROOT_REUSE.md',
        'REVIEW_MESSAGE.txt', 'base-default-off.patch',
        'unified-armv7l-experiment.patch', 'OPT_OUT_CONFIG.reviewed.csv',
        'macro-16-case-summary.json', 'project-config-probe.json',
        'local-admission-tests.log')),
    *('task_d_libgcc/' + n for n in (
        'REPORT.md', 'replay_diagnostic.py', 'audit_qb_thinlto.py',
        'audit_qb_thinlto.patch', 'test_runtime_deps.py', 'scan_archive.py',
        'test-runtime-deps.json', 'artifact-hashes.txt',
        'existing-pair-runtime-dependency-summary.json')),
    *('task_e_isa/' + n for n in (
        'REPORT.md', 'audit_divide_helpers.py', 'divide-helper-samples.csv',
        'divide.ll', 'divide-armv7a.s', 'divide-hwdiv.s')),
    *('task_f_gfm/' + n for n in (
        'REPORT.md', 'results.json', 'artifact-hashes.txt',
        'harfbuzz-codegen-resource.txt', 'harfbuzz-subset.cgdata',
        'harfbuzz-subset.cgdata.txt', 're2.cgdata', 'gst.cgdata',
        'lwe-tuv.cgdata')),
    *('task_g_runtime/' + n for n in ('REPORT.md', 'runtime-evidence.json')),
    *('task_h_ledger/' + n for n in (
        'REPORT.md', 'SELFTEST_COMMANDS.md', 'binary_diff_report.py',
        'gstreamer-thinlto-binary-diff.md', 'relr-image-binary-diff.md')),
]
for side in ('baseline', 'thinlto'):
    FILES.extend('task_d_libgcc/' + side + '/' + n for n in (
        'original-link-argv.json', 'diagnostic-command.json', 'result.json',
        'stdout.log', 'stderr.log', 'why-extract.txt'))


def main() -> None:
    assert (TARGET.parent.parent / '.git').is_dir(), 'unexpected research checkout'
    assert not TARGET.exists(), 'refusing to overwrite existing publication tree'
    missing = [p for p in FILES if not (SOURCE / p).is_file()]
    assert not missing, f'missing reviewed evidence: {missing}'
    for rel in FILES:
        dest = TARGET / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        copy2(SOURCE / rel, dest)
    manifest = '\n'.join(
        f'{sha256((TARGET / rel).read_bytes()).hexdigest()}  {rel}'
        for rel in sorted(FILES)
    ) + '\n'
    (TARGET / 'SHA256SUMS').write_text(manifest)
    print(f'Copied {len(FILES)} selected files to {TARGET}')


if __name__ == '__main__':
    main()
