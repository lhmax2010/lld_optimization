#!/usr/bin/env python3
"""Bounded join of existing G0 measurements with matching image inventory."""
import csv
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
g0={r['path']:r for r in csv.DictReader((ROOT/'experiments/system_runtime_memory_hotspots/g0/run_20261203_root/elf-hotspots-top30.csv').open())}
inv={r['path']:r for r in csv.DictReader((ROOT/'experiments/quickbuild_image_validation/matched_baseline_1247737/baseline-elf-inventory.csv').open())}
paths=['/usr/share/chromium-efl/lib/libchromium-impl.so','/usr/share/chromium-efl/lib/libv8.so','/usr/lib/libgio-2.0.so.0.8000.5','/usr/lib/libblkid.so.1.1.0']
rows=[]
for p in paths:
 r=g0[p];i=inv.get(p);same=bool(i and i['sha256']==r['device_sha256'])
 rows.append({'path':p,'device_sha256':r['device_sha256'],'g0_pss_kib':r['pss_kib_median'],'g0_private_dirty_kib':r['private_dirty_kib_median'],'g0_code_rss_kib_sum':r['code_rss_kib_median'],'g0_mapped_processes':r['mapped_processes_max'],'exact_static_identity':same,'elf_text_bytes':i['.text'] if same else 'UNKNOWN','dynsym_bytes':i['.dynsym'] if same else 'UNKNOWN','dynstr_bytes':i['.dynstr'] if same else 'UNKNOWN','relative_relocations':i['relative_relocations'] if same else 'UNKNOWN'})
with (HERE/'hotspots.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
for r in rows:print(r)
