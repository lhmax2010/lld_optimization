#!/usr/bin/env python3
"""Classify the EHABI entry covering each outlined helper symbol."""
import bisect
import collections
import json
import re
from pathlib import Path

E = Path(__file__).resolve().parent
R = E / 'rootless/candidate'
symbols = (R / 'symbols.txt').read_text()
unwind = (R / 'unwind.txt').read_text()
helpers = [(int(addr, 16) & ~1, name) for addr, name in re.findall(
    r'^\s*\d+:\s+([0-9a-fA-F]+)\s+\d+\s+FUNC\s+LOCAL\s+DEFAULT\s+\S+\s+(OUTLINED_FUNCTION_[^\s]+)',
    symbols, re.M)]
entries = sorted((int(addr, 16), name, descriptor) for addr, name, descriptor in re.findall(
    r'^0x([0-9a-fA-F]+) <([^>]+)>:\s*(.*)$', unwind, re.M))
addresses = [row[0] for row in entries]
counts, examples = collections.Counter(), {}
for address, name in helpers:
    index = bisect.bisect_right(addresses, address) - 1
    if index < 0:
        kind = 'no_prior_entry'
        covering = None
    else:
        covering = entries[index]
        owner = 'outlined' if covering[1].startswith('OUTLINED_FUNCTION_') else 'other'
        kind = owner + ('_cantunwind' if 'cantunwind' in covering[2] else '_unwindable')
    counts[kind] += 1
    examples.setdefault(kind, {'helper_address': hex(address), 'helper': name,
                               'covering_entry': covering})
result = {'helper_symbol_count': len(helpers), 'unique_helper_addresses': len({x[0] for x in helpers}),
          'exidx_entry_count': len(entries), 'classifications': dict(counts),
          'examples': examples,
          'scope': 'static exidx coverage only; no thrown exception or stack-unwind runtime test'}
(R / 'ehabi-helper-coverage.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
raise SystemExit(0 if len(helpers) > 0 and not any(k.startswith(('no_prior', 'other')) for k in counts) else 1)
