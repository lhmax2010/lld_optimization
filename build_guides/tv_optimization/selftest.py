#!/usr/bin/env python3
"""Tiny synthetic runner contract test; never a TV optimization result."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
local = HERE / 'local-output'
local.mkdir(exist_ok=True)
case = Path(tempfile.mkdtemp(prefix='runner-selftest-', dir=local))
source, task = case / 'source', case / 'task'
source.mkdir(); task.mkdir()
(source / 'tiny.c').write_text('int tiny(void) { return 7; }\n')
subprocess.run(['git', 'init', '-q', str(source)], check=True)
subprocess.run(['git', '-C', str(source), 'add', 'tiny.c'], check=True)
subprocess.run(['git', '-C', str(source), '-c', 'user.name=Guide Test',
                '-c', 'user.email=guide@example.invalid', 'commit', '-qm', 'fixture'], check=True)
commit = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
product = case / 'synthetic-product-manifest.txt'
product.write_text(json.dumps({'product_id': 'SYNTHETIC TEST ONLY',
    'platform_kind': 'rpi4-headed', 'image_sha256': '0' * 64,
    'package_manifest_sha256': '1' * 64,
    'selected_packages': [{'package_name': 'synthetic',
                           'manifest_line_sha256': '2' * 64}]}) + '\n')
lock = case / 'synthetic-dependency-lock.txt'
lock.write_text('gcc and binutils host fixture only\n')
tools = {'compiler': '/usr/bin/gcc', 'readelf': '/usr/bin/readelf'}
base = ['/usr/bin/gcc', '-O1', '-fPIC', '-shared', '{source_dir}/tiny.c',
        '-o', '{output_dir}/libtiny.so']
(task / 'manifest.json').write_text(json.dumps({
    'source_vcs_commit': commit, 'source_archive_sha256': None,
    'platform_kind': 'rpi4-headed', 'reference_image_sha256': '0' * 64,
    'allowed_variants': ['one_define']}) + '\n')
(task / 'manifest.local.json').write_text(json.dumps({
    'source_dir': str(source), 'source_commit': commit,
    'product_manifest': str(product), 'product_manifest_sha256': digest(product),
    'product_package_line_sha256': '2' * 64,
    'build_config_files': [{'path': str(source / 'tiny.c'),
                            'sha256': digest(source / 'tiny.c')}],
    'dependency_lock': str(lock), 'dependency_lock_sha256': digest(lock),
    'toolchain': {k: {'path': v, 'sha256': digest(v)} for k, v in tools.items()},
    'minimum_free_gib': 0, 'baseline_argv': base,
    'variants': {'one_define': {
        'argv': base[:2] + ['-DVARIANT=1'] + base[2:],
        'candidate_only_tokens': ['-DVARIANT=1'],
        'candidate_patch': None}},
    'elf_relpaths': ['libtiny.so'], 'rpm_relpaths': [], 'binary_relpaths': []}, indent=2) + '\n')
env = os.environ | {'TV_BUILD_ROOT': str(case / 'work'), 'TV_BUILD_JOBS': '1'}
runner = str(HERE / 'lib/runner.py')
for action in ('prepare', 'baseline', 'candidate', 'analyze'):
    argv = [sys.executable, runner, str(task), action]
    if action in ('candidate', 'analyze'):
        argv.append('one_define')
    subprocess.run(argv, env=env, check=True, stdout=subprocess.DEVNULL)
env.update({'TV_EXPORT_APPROVED': '1', 'TV_EXPORT_ROOT': str(case / 'export')})
subprocess.run([sys.executable, runner, str(task), 'collect', 'one_define'],
               env=env, check=True, stdout=subprocess.DEVNULL)
rows = (case / 'work/task/analysis-one_define.csv').read_text().splitlines()
assert len(rows) == 3, rows
assert (case / 'export/task-one_define-selected-evidence.tar.gz').is_file()
manifest_path = task / 'manifest.local.json'
frozen = json.loads(manifest_path.read_text())
for label, change in (
    ('wrong_package_line', lambda m: m.update(product_package_line_sha256='f' * 64)),
    ('wrong_build_config', lambda m: m['build_config_files'][0].update(sha256='f' * 64)),
    ('missing_candidate_token', lambda m: m['variants']['one_define'].update(
        candidate_only_tokens=['-DNOT_PRESENT=1'])),
):
    altered = json.loads(json.dumps(frozen))
    change(altered)
    manifest_path.write_text(json.dumps(altered) + '\n')
    trial_env = env | {'TV_BUILD_ROOT': str(case / ('negative-' + label))}
    rejected = subprocess.run([sys.executable, runner, str(task), 'prepare'],
                              env=trial_env, text=True, capture_output=True)
    assert rejected.returncode != 0 and 'BLOCKED:' in rejected.stderr, (label, rejected)
manifest_path.write_text(json.dumps(frozen, indent=2) + '\n')
static_path = task / 'manifest.json'
static = json.loads(static_path.read_text())
static['reference_image_sha256'] = 'f' * 64
static_path.write_text(json.dumps(static) + '\n')
wrong_image = subprocess.run([sys.executable, runner, str(task), 'prepare'],
                             env=env | {'TV_BUILD_ROOT': str(case / 'negative-image')},
                             text=True, capture_output=True)
assert wrong_image.returncode and 'reference RPi4 image SHA-256 mismatch' in wrong_image.stderr
print('PASS synthetic prepare/shared-baseline/candidate/analyze/collect', case)
print('PASS negative package/config/candidate-delta/RPi4-image admission checks')
print('This test uses host GCC and a two-line fixture; it is not a TV build.')
