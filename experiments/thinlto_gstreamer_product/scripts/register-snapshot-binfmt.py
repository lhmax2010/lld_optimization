"""Restore only ARM's exact handler from the cached snapshot RPM in our private user namespace."""
from pathlib import Path
import re,json
A=Path(__file__).resolve().parents[1]
s=(A/'evidence/qemu-cross-package-scripts.txt').read_text()
entry=re.search(r"^setbinfmt 'arm' '([^']+)'",s,re.M).group(1)
base=Path('/proc/sys/fs/binfmt_misc')
if (base/'arm').exists():(base/'arm').write_text('-1\n')
(base/'register').write_text(entry+'\n')
print('Private namespace ARM handler restored from snapshot RPM:',(base/'arm').read_text(),flush=True)
