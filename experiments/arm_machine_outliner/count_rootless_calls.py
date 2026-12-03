#!/usr/bin/env python3
"""Count machine-outliner callsites in each unstripped target ELF."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

E = Path(__file__).resolve().parent
R = E / 'rootless'
OLD = E.parents[1] / 'experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
assert len(sys.argv) == 2 and sys.argv[1] in ('baseline', 'candidate')
stage = sys.argv[1]
elf = R / stage / 'liblightweight-web-engine.common-impl.so'
assert elf.is_file()
cmd = ['bwrap', '--unshare-user', '--uid', '0', '--gid', '0', '--ro-bind', str(OLD), '/',
       '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--ro-bind', str(elf), '/tmp/target',
       '/emul/usr/bin/llvm-objdump', '-d', '--no-show-raw-insn', '/tmp/target']
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
counts, opcodes, examples, line_count = {}, {}, [], 0
for line in proc.stdout:
    line_count += 1
    opcode = re.search(r'\b(?:bl|b|blx)\b', line)
    if 'OUTLINED_FUNCTION_' not in line or opcode is None:
        continue
    match = re.search(r'OUTLINED_FUNCTION_[A-Za-z0-9_.$]+', line)
    if match:
        name = match.group(0)
        counts[name] = counts.get(name, 0) + 1
        opcodes[opcode.group(0)] = opcodes.get(opcode.group(0), 0) + 1
        if len(examples) < 20:
            examples.append(line.strip())
stderr = proc.stderr.read()
rc = proc.wait(timeout=60)
with elf.open('rb') as stream:
    elf_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
row = {'stage': stage, 'argv': cmd, 'exit_code': rc, 'elf_sha256': elf_hash,
       'disassembly_lines': line_count, 'calls_by_helper': counts,
       'call_count': sum(counts.values()), 'transfer_opcodes': opcodes,
       'examples': examples, 'stderr': stderr[:1000]}
(R / stage / 'outlined-calls.json').write_text(json.dumps(row, indent=2) + '\n')
print(stage, 'disassembly lines', line_count, 'outlined direct calls', row['call_count'], 'exit', rc)
sys.exit(rc)
