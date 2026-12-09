#!/usr/bin/env python3
"""Real ELF-pair regression checks for compiler runtime dependency auditing."""
import json
from pathlib import Path
from audit_qb_thinlto import elf_metadata, runtime_dependency_changes

ROOT = Path('/home/linhao/lss/LLD_Optimization')


def pair(relative_base, relative_candidate):
    return runtime_dependency_changes(elf_metadata(ROOT / relative_base),
                                      elf_metadata(ROOT / relative_candidate))


harfbuzz = pair(
    'experiments/thinlto_public_perf/bench/stage/harfbuzz/baseline/usr/lib/libharfbuzz-subset.so.0.60822.0',
    'experiments/thinlto_public_perf/bench/stage/harfbuzz/thinlto/usr/lib/libharfbuzz-subset.so.0.60822.0')
assert harfbuzz['added_needed'] == ['libgcc_s.so.1'], harfbuzz
assert 'GCC_3.5' in harfbuzz['added_versions'], harfbuzz

gstreamer = pair(
    'experiments/thinlto_gstreamer_product/runtime/baseline/usr/lib/libgstreamer-1.0.so.0.2411.0',
    'experiments/thinlto_gstreamer_product/runtime/candidate/usr/lib/libgstreamer-1.0.so.0.2411.0')
assert all(not values for values in gstreamer.values()), gstreamer

print(json.dumps({'HarfBuzz-subset': harfbuzz, 'GStreamer-core': gstreamer}, indent=2))
