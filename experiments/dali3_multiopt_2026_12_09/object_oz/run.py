#!/usr/bin/env python3
"""Replay Dali3 bridge object with only the spec's final C++ -Os changed to -Oz."""
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
module_path = HERE.parent / 'object_outliner/run.py'
spec = importlib.util.spec_from_file_location('dali_object_replay', module_path)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)
replay.HERE = HERE


def summary(path):
    sections = replay.sections(path)
    return {'object_bytes': path.stat().st_size,
            'code_bytes': sum(s['size'] for s in sections.values() if s['flags'] & 4),
            'allocated_bytes': sum(s['size'] for s in sections.values() if s['flags'] & 2),
            'arm_exidx_bytes': sum(s['size'] for name, s in sections.items()
                                   if name.startswith('.ARM.exidx'))}


def main():
    args = replay.compiler_argv()
    os_indices = [i for i, flag in enumerate(args) if flag == '-Os']
    if len(os_indices) != 2:
        raise SystemExit(f'BLOCKED: expected two original -Os flags, found {len(os_indices)}')
    original = replay.ROOT / replay.BUILD.lstrip('/') / replay.OBJECT
    baseline = replay.build(args, 'baseline')
    original_sections, baseline_sections = replay.sections(original), replay.sections(baseline)
    changed = sorted(name for name in set(original_sections) | set(baseline_sections)
                     if original_sections.get(name) != baseline_sections.get(name))
    if changed != ['.GCC.command.line']:
        raise SystemExit(f'BLOCKED: Baseline replay drift: {changed}')
    args[os_indices[-1]] = '-Oz'
    candidate = replay.build(args, 'oz')
    record = {'original_sha256': replay.digest(original),
              'baseline_replay_sha256': replay.digest(baseline),
              'candidate_sha256': replay.digest(candidate),
              'baseline_replay_changed_sections': changed,
              'compiler_sha256': replay.digest(replay.ROOT / 'emul/usr/bin/clang-22'),
              'baseline': summary(baseline), 'oz': summary(candidate)}
    (HERE / 'results.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
