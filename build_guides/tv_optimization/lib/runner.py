#!/usr/bin/env python3
"""Fail-closed, local-only runner for owner-supplied TV build contracts.

This guide contains no TV-internal source, credentials, or guessed build argv.
Each task's manifest.local.json is supplied on the internal build machine.
"""
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time

TASK = Path(sys.argv[1]).resolve()
ACTION = sys.argv[2]
ROOT = Path(os.environ.get('TV_BUILD_ROOT', '')).expanduser()


def die(message):
    raise SystemExit('BLOCKED: ' + message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def task_input_path(value):
    path = Path(value)
    return path if path.is_absolute() else (TASK / path).resolve()


def command(argv, cwd=None, stdout=None):
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
        die('invalid argv; use an explicit JSON string array')
    return subprocess.run(argv, cwd=cwd, check=True, text=True, stdout=stdout)


def load():
    if not ROOT.is_absolute() or str(ROOT) in ('/', '.'):
        die('set TV_BUILD_ROOT to a dedicated absolute path on the internal machine')
    static = json.loads((TASK / 'manifest.json').read_text())
    local_path = TASK / 'manifest.local.json'
    if not local_path.is_file():
        die(f'fill {local_path.name} from the example; keep it untracked')
    local = json.loads(local_path.read_text())
    for key in ('source_dir', 'source_commit', 'toolchain', 'dependency_lock',
                'baseline_argv', 'variants', 'elf_relpaths', 'rpm_relpaths',
                'binary_relpaths',
                'product_manifest', 'product_manifest_sha256',
                'product_package_line_sha256', 'build_config_files'):
        if key not in local or local[key] is None:
            die(f'{key} is not confirmed in manifest.local.json')
    if static['source_vcs_commit'] and local['source_commit'] != static['source_vcs_commit']:
        die('source commit disagrees with reviewed source VCS')
    if not static['source_vcs_commit'] and local.get('source_vcs_confirmed_by_owner') is not True:
        die('actual TV kernel/source commit needs owner attestation')
    if not isinstance(local['build_config_files'], list) or not local['build_config_files']:
        die('record at least one actual build config/spec and its SHA-256')
    if not isinstance(local['binary_relpaths'], list):
        die('binary_relpaths must be a list (empty for packages without boot artifacts)')
    if static.get('kind') == 'kernel' and not local['binary_relpaths']:
        die('record the actual compressed kernel/boot artifact in binary_relpaths')
    if not re.fullmatch(r'[0-9a-fA-F]{64}', str(local['product_package_line_sha256'])):
        die('product_package_line_sha256 must bind an exact selected package entry')
    for item in local['build_config_files']:
        if (not isinstance(item, dict) or not isinstance(item.get('path'), str) or
                not re.fullmatch(r'[0-9a-fA-F]{64}', str(item.get('sha256')))):
            die('each build config/spec requires a path and SHA-256')
    if not isinstance(local['baseline_argv'], list) or not local['baseline_argv']:
        die('baseline_argv must contain the actual build command')
    if not isinstance(local['variants'], dict) or not local['variants']:
        die('at least one reviewed candidate variant is required')
    for name, variant in local['variants'].items():
        if not re.fullmatch(r'[a-z0-9_]+', name) or name not in static['allowed_variants']:
            die(f'unreviewed candidate variant: {name}')
        argv = variant.get('argv')
        if not isinstance(argv, list) or not argv:
            die(f'{name}: actual candidate argv missing')
        only = variant.get('candidate_only_tokens', [])
        if not only and not variant.get('candidate_patch'):
            die(f'{name}: declare the sole candidate change')
        if not isinstance(only, list) or any(not isinstance(x, str) or not x for x in only):
            die(f'{name}: invalid candidate-only tokens')
        if any(x in local['baseline_argv'] or x not in argv for x in only):
            die(f'{name}: declared candidate-only token absent or already in Baseline')
        if [x for x in argv if x not in only] != local['baseline_argv']:
            die(f'{name}: candidate argv differs beyond declared tokens')
    return static, local


def verify(static, local):
    src = Path(local['source_dir']).resolve()
    if not (src / '.git').exists():
        die('source_dir must be a local Git checkout')
    actual = subprocess.check_output(['git', '-C', str(src), 'rev-parse', 'HEAD'], text=True).strip()
    if actual != local['source_commit']:
        die(f'source HEAD mismatch: {actual}')
    dirty = subprocess.check_output(['git', '-C', str(src), 'status', '--porcelain'], text=True)
    if dirty:
        die('source checkout has uncommitted changes')
    for name, item in local['toolchain'].items():
        if (not isinstance(item, dict) or not isinstance(item.get('path'), str) or
                not re.fullmatch(r'[0-9a-fA-F]{64}', str(item.get('sha256')))):
            die(f'toolchain path/SHA-256 missing: {name}')
        path = Path(item['path'])
        if not path.is_file() or digest(path) != item['sha256']:
            die(f'toolchain identity mismatch: {name}')
    lock = Path(local['dependency_lock'])
    if not lock.is_file() or digest(lock) != local.get('dependency_lock_sha256'):
        die('dependency lock identity mismatch')
    product = task_input_path(local['product_manifest'])
    if not product.is_file() or digest(product) != local['product_manifest_sha256']:
        die('actual TV product manifest identity mismatch')
    try:
        tv = json.loads(product.read_text())
    except (ValueError, UnicodeError):
        die('product manifest must be the approved product-admission JSON summary')
    if (not tv.get('product_id') or len(tv.get('image_sha256', '')) != 64 or
            not tv.get('package_manifest_sha256')):
        die('development-platform identity summary is incomplete')
    expected_platform = static.get('platform_kind', 'tv-product')
    if tv.get('platform_kind', 'tv-product') != expected_platform:
        die('identity summary belongs to a different development platform')
    reference_image = static.get('reference_image_sha256')
    if reference_image and tv['image_sha256'] != reference_image:
        die('reference RPi4 image SHA-256 mismatch')
    prefix = static.get('product_package_prefix')
    package_entries = tv.get('selected_packages', [])
    if not any((not prefix or p.get('package_name', '').startswith(prefix)) and
               p.get('manifest_line_sha256') == local['product_package_line_sha256']
               for p in package_entries):
        die('exact package entry is not evidenced in the TV product manifest')
    for item in local['build_config_files']:
        path = Path(item['path'])
        if not path.is_file() or digest(path) != item['sha256']:
            die(f'build config/spec identity mismatch: {path.name}')
    required_config = static.get('required_build_config_sha256')
    if required_config and required_config not in {x['sha256'] for x in local['build_config_files']}:
        die('declared build configuration does not include the reviewed source spec')
    if static.get('kind') == 'kernel' and (not tv.get('kernel_image_sha256') or
            not tv.get('kernel_config_sha256') or
            tv.get('kernel_source_commit') != local['source_commit']):
        die('kernel image/config/source identities are incomplete or mismatched')
    if (static.get('kind') == 'kernel' and
            tv['kernel_config_sha256'] not in {x['sha256'] for x in local['build_config_files']}):
        die('frozen kernel config hash is not among the declared build inputs')
    if local.get('source_archive'):
        p = Path(local['source_archive'])
        expected = static.get('source_archive_sha256') or local.get('source_archive_sha256')
        if not expected or not p.is_file() or digest(p) != expected:
            die('source archive identity mismatch')
    for name, variant in local['variants'].items():
        if variant.get('candidate_patch'):
            p = Path(variant['candidate_patch'])
            if not p.is_file() or digest(p) != variant.get('candidate_patch_sha256'):
                die(f'{name}: candidate patch identity mismatch')
    jobs = int(os.environ.get('TV_BUILD_JOBS', '1'))
    if not 1 <= jobs <= 64:
        die('TV_BUILD_JOBS must be 1..64')
    need_gib = int(local.get('minimum_free_gib', 0))
    if shutil.disk_usage(ROOT.parent if ROOT.parent.exists() else '/').free < need_gib * (1024**3):
        die(f'less than {need_gib} GiB free on build volume')
    return src, jobs


def checkout(src, side, commit, patch):
    dest = ROOT / TASK.name / side / 'source'
    if dest.exists():
        actual = subprocess.check_output(['git', '-C', str(dest), 'rev-parse', 'HEAD'], text=True).strip()
        if actual != commit:
            die(f'existing {side} checkout has wrong commit')
        if patch:
            command(['git', '-C', str(dest), 'apply', '--reverse', '--check', str(patch)])
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    command(['git', 'clone', '--shared', '--no-checkout', str(src), str(dest)])
    command(['git', '-C', str(dest), 'checkout', '--detach', commit])
    if patch:
        command(['git', '-C', str(dest), 'apply', '--check', str(patch)])
        command(['git', '-C', str(dest), 'apply', str(patch)])
    return dest


def prepare(static, local):
    src, jobs = verify(static, local)
    ROOT.mkdir(parents=True, exist_ok=True)
    checkout(src, 'baseline', local['source_commit'], None)
    record = {
        'task': TASK.name, 'source_commit': local['source_commit'],
        'manifest_sha256': digest(TASK / 'manifest.json'),
        'local_manifest_sha256': digest(TASK / 'manifest.local.json'),
        'dependency_lock_sha256': local['dependency_lock_sha256'],
        'product_package_line_sha256': local['product_package_line_sha256'],
        'build_config_files': {str(x['path']): x['sha256'] for x in local['build_config_files']},
        'toolchain': {k: v['sha256'] for k, v in local['toolchain'].items()},
        'jobs': jobs,
        'candidate_patches': {k: v.get('candidate_patch_sha256')
                              for k, v in local['variants'].items()},
    }
    dest = ROOT / TASK.name / 'identity.json'
    if dest.exists() and json.loads(dest.read_text()) != record:
        die('existing task root has a different frozen input identity; choose a new TV_BUILD_ROOT')
    dest.write_text(json.dumps(record, indent=2) + '\n')
    print(dest)


def build(static, local, side, variant_name=None):
    original, _ = verify(static, local)
    variant = local['variants'].get(variant_name) if variant_name else None
    if side == 'candidate' and variant is None:
        die('pass a reviewed candidate name')
    label = f'candidate_{variant_name}' if variant else 'baseline'
    base = ROOT / TASK.name / label
    identity = ROOT / TASK.name / 'identity.json'
    if not identity.is_file():
        die('run prepare.sh first')
    frozen = json.loads(identity.read_text())
    if (frozen['local_manifest_sha256'] != digest(TASK / 'manifest.local.json') or
            frozen['manifest_sha256'] != digest(TASK / 'manifest.json')):
        die('manifest changed after prepare; choose a new TV_BUILD_ROOT')
    src = checkout(original, label, local['source_commit'],
                   variant.get('candidate_patch') if variant else None)
    out = base / 'output'
    out.mkdir(parents=True, exist_ok=True)
    jobs = int(os.environ.get('TV_BUILD_JOBS', '1'))
    argv = variant['argv'] if variant else local['baseline_argv']
    values = {'{source_dir}': str(src), '{output_dir}': str(out), '{jobs}': str(jobs)}
    def expand(token):
        for key, value in values.items():
            token = token.replace(key, value)
        return token
    argv = [expand(x) for x in argv]
    cmd_hash = hashlib.sha256(json.dumps(argv).encode()).hexdigest()
    result_path = base / 'result.json'
    if result_path.exists():
        old = json.loads(result_path.read_text())
        if old.get('exit') == 0 and old.get('argv_sha256') == cmd_hash:
            print(f'{label}: already completed with matching argv; resume skipped')
            return
        die(f'{label} already has a different or failed attempt; inspect it and choose a new TV_BUILD_ROOT')
    limit = os.environ.get('TV_MEMORY_MAX_MIB')
    if limit:
        if int(limit) < 512 or not shutil.which('systemd-run'):
            die('memory limit requires systemd-run --user and at least 512 MiB')
        argv = ['systemd-run', '--user', '--scope', '-p', f'MemoryMax={limit}M',
                '-p', 'MemorySwapMax=0', '--', *argv]
    timed = ['/usr/bin/time', '-v', '-o', str(base / 'resource.txt'), *argv]
    (base / 'command.json').write_text(json.dumps({'argv': argv, 'cwd': str(src),
        'argv_sha256': cmd_hash, 'source_commit': local['source_commit'],
        'toolchain': {k: v['sha256'] for k, v in local['toolchain'].items()}}, indent=2) + '\n')
    start = time.time()
    with (base / 'build.log').open('w') as log:
        rc = subprocess.run(timed, cwd=src, stdout=log, stderr=subprocess.STDOUT).returncode
    result_path.write_text(json.dumps({'exit': rc, 'elapsed_wall_s': time.time()-start,
        'argv_sha256': cmd_hash, 'output': str(out)}, indent=2) + '\n')
    if rc:
        die(f'{label} build failed ({rc}); full log retained at {base / "build.log"}')


def elf_metrics(path, readelf):
    sec = subprocess.check_output([readelf, '-W', '-S', str(path)], text=True)
    segments = subprocess.check_output([readelf, '-W', '-l', str(path)], text=True)
    sizes = {}
    for line in sec.splitlines():
        m = re.match(r'^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+\S+\s+\S+\s+([0-9a-fA-F]+)', line)
        if m:
            sizes[m.group(1)] = int(m.group(2), 16)
    load = 0
    for line in segments.splitlines():
        words = line.split()
        if words and words[0] == 'LOAD':
            load += int(words[4], 16)
    return {s: sizes.get(s, 0) for s in ('.text', '.rodata', '.data.rel.ro', '.ARM.exidx',
            '.ARM.extab', '.rel.dyn', '.relr.dyn', '.dynsym', '.dynstr')} | {'pt_load_filesz_sum': load}


def analyze(static, local, variant_name):
    verify(static, local)
    if variant_name not in local['variants']:
        die('pass a reviewed candidate name')
    rows = []
    for side in ('baseline', f'candidate_{variant_name}'):
        base = ROOT / TASK.name / side
        result = json.loads((base / 'result.json').read_text())
        if result['exit']:
            die(f'{side} build not successful')
        for kind, names in (('ELF', local['elf_relpaths']), ('RPM', local['rpm_relpaths']),
                            ('BINARY', local['binary_relpaths'])):
            for rel in names:
                if Path(rel).is_absolute() or '..' in Path(rel).parts:
                    die('artifact path must be relative to output')
                p = base / 'output' / rel
                if not p.is_file():
                    die(f'missing {side} artifact {rel}')
                row = {'side': side, 'kind': kind, 'path': rel,
                       'bytes': p.stat().st_size, 'sha256': digest(p)}
                if kind == 'ELF':
                    row.update(elf_metrics(p, local['toolchain']['readelf']['path']))
                rows.append(row)
    out = ROOT / TASK.name / f'analysis-{variant_name}.csv'
    with out.open('w', newline='') as f:
        w = csv.DictWriter(f, sorted({k for r in rows for k in r}))
        w.writeheader(); w.writerows(rows)
    print(out)
    print('ABI, EHABI, security, function and device performance remain separate gates.')


def collect(static, local, variant_name):
    if variant_name not in local['variants']:
        die('pass a reviewed candidate name')
    if os.environ.get('TV_EXPORT_APPROVED') != '1':
        die('set TV_EXPORT_APPROVED=1 only after owner review of selected evidence')
    base = ROOT / TASK.name
    analysis = base / f'analysis-{variant_name}.csv'
    if not analysis.is_file():
        die('run analyze.sh first')
    export = Path(os.environ.get('TV_EXPORT_ROOT', ''))
    if not export.is_absolute() or str(export) == '/':
        die('set TV_EXPORT_ROOT to a dedicated absolute local directory')
    export.mkdir(parents=True, exist_ok=True)
    bundle = export / (TASK.name + '-' + variant_name + '-selected-evidence.tar.gz')
    if bundle.exists():
        die('refusing to replace an existing export')
    with tarfile.open(bundle, 'w:gz') as tf:
        tf.add(base / 'identity.json', arcname='identity.json')
        tf.add(analysis, arcname=analysis.name)
        for side in ('baseline', f'candidate_{variant_name}'):
            for rel in ('command.json', 'result.json', 'resource.txt'):
                tf.add(base / side / rel, arcname=f'{side}/{rel}')
            lines = (base / side / 'build.log').read_text(errors='replace').splitlines()[-80:]
            excerpt = export / f'{TASK.name}-{side}-log-tail.txt'
            excerpt.write_text('\n'.join(lines) + '\n')
            tf.add(excerpt, arcname=f'{side}/log-tail.txt')
        report = base / 'REPORT.md'
        if report.is_file():
            tf.add(report, arcname='REPORT.md')
    print(bundle, digest(bundle))
    print('Local export only; no network upload or git push is performed by this script.')


if __name__ == '__main__':
    static, local = load()
    if ACTION == 'prepare': prepare(static, local)
    elif ACTION == 'baseline': build(static, local, ACTION)
    elif ACTION == 'candidate': build(static, local, ACTION, sys.argv[3] if len(sys.argv) > 3 else None)
    elif ACTION == 'analyze': analyze(static, local, sys.argv[3] if len(sys.argv) > 3 else None)
    elif ACTION == 'collect': collect(static, local, sys.argv[3] if len(sys.argv) > 3 else None)
    else: die('unknown action')
