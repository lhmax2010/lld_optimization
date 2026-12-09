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
    'image_sha256': '0' * 64, 'package_manifest_sha256': '1' * 64,
    'selected_packages': [{'package_name': 'synthetic'}]}) + '\n')
lock = case / 'synthetic-dependency-lock.txt'
lock.write_text('gcc and binutils host fixture only\n')
tools = {'compiler': '/usr/bin/gcc', 'readelf': '/usr/bin/readelf'}
base = ['/usr/bin/gcc', '-O1', '-fPIC', '-shared', '{source_dir}/tiny.c',
        '-o', '{output_dir}/libtiny.so']
(task / 'manifest.json').write_text(json.dumps({
    'source_vcs_commit': commit, 'source_archive_sha256': None,
    'allowed_variants': ['one_define']}) + '\n')
(task / 'manifest.local.json').write_text(json.dumps({
    'source_dir': str(source), 'source_commit': commit,
    'product_manifest': str(product), 'product_manifest_sha256': digest(product),
    'dependency_lock': str(lock), 'dependency_lock_sha256': digest(lock),
    'toolchain': {k: {'path': v, 'sha256': digest(v)} for k, v in tools.items()},
    'minimum_free_gib': 0, 'baseline_argv': base,
    'variants': {'one_define': {
        'argv': base[:2] + ['-DVARIANT=1'] + base[2:],
        'candidate_only_tokens': ['-DVARIANT=1'],
        'candidate_patch': None}},
    'elf_relpaths': ['libtiny.so'], 'rpm_relpaths': []}, indent=2) + '\n')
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
print('PASS synthetic prepare/shared-baseline/candidate/analyze/collect', case)
print('This test uses host GCC and a two-line fixture; it is not a TV build.')
