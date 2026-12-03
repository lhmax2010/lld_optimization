#!/usr/bin/env python3
"""Check whether EHABI cantunwind outlined helpers contain call instructions."""
import bisect
import json
import re
import subprocess
from pathlib import Path

E = Path(__file__).resolve().parent
R = E / 'rootless/candidate'
OLD = E.parents[1] / 'experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
elf = R / 'liblightweight-web-engine.common-impl.so'
symbols = (R / 'symbols.txt').read_text()
unwind = (R / 'unwind.txt').read_text()
helpers = [(int(addr, 16) & ~1, int(size), name) for addr, size, name in re.findall(
    r'^\s*\d+:\s+([0-9a-fA-F]+)\s+(\d+)\s+FUNC\s+LOCAL\s+DEFAULT\s+\S+\s+(OUTLINED_FUNCTION_[^\s]+)',
    symbols, re.M)]
entries = sorted((int(addr, 16), name, descriptor) for addr, name, descriptor in re.findall(
    r'^0x([0-9a-fA-F]+) <([^>]+)>:\s*(.*)$', unwind, re.M))
addresses = [entry[0] for entry in entries]
at_risk = {}
for address, size, name in helpers:
    index = bisect.bisect_right(addresses, address) - 1
    if index >= 0 and 'cantunwind' in entries[index][2]:
        at_risk[address] = {'name': name, 'size': size, 'calls': []}
cmd = ['bwrap', '--unshare-user', '--uid', '0', '--gid', '0', '--ro-bind', str(OLD), '/',
       '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--ro-bind', str(elf), '/tmp/target',
       '/emul/usr/bin/llvm-objdump', '-d', '--no-show-raw-insn', '/tmp/target']
p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
active = None
for line in p.stdout:
    heading = re.match(r'^\s*([0-9a-fA-F]+) <([^>]+)>:', line)
    if heading:
        address = int(heading.group(1), 16)
        active = at_risk.get(address)
        continue
    if active is not None and re.search(r'\b(?:bl|blx)\b', line):
        active['calls'].append(line.strip())
stderr = p.stderr.read()
rc = p.wait(timeout=60)
result = {'cantunwind_helper_count': len(at_risk),
          'helpers_with_calls': sum(bool(x['calls']) for x in at_risk.values()),
          'call_examples': [{'address': hex(a), **v} for a, v in at_risk.items() if v['calls']][:20],
          'objdump_exit': rc, 'objdump_stderr': stderr[:500],
          'scope': 'static call-instruction screening; exception propagation still requires runtime test'}
(R / 'cantunwind-helper-calls.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({k: v for k, v in result.items() if k != 'call_examples'}, indent=2))
raise SystemExit(rc)
