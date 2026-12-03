#!/usr/bin/env python3
"""Measure a controlled XZ preset on the two packaged target ELF files."""
import hashlib
import json
import lzma
from pathlib import Path

E = Path(__file__).resolve().parent
D = E / 'rootless/rpm_analysis'
TARGET = 'usr/lib/lwe/common/liblightweight-web-engine.common-impl.so'
rows = {}
for stage in ('baseline', 'candidate'):
    p = D / (stage + '-payload') / TARGET
    raw = p.read_bytes()
    packed = lzma.compress(raw, format=lzma.FORMAT_XZ, preset=5)
    rows[stage] = {'elf_bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                   'xz5_bytes': len(packed)}
rows['delta_xz5_bytes'] = rows['candidate']['xz5_bytes'] - rows['baseline']['xz5_bytes']
rows['note'] = 'Standalone XZ preset 5 diagnostic, not the RPM payload size.'
(D / 'target-xz5-comparison.json').write_text(json.dumps(rows, indent=2) + '\n')
print(json.dumps(rows, indent=2))
