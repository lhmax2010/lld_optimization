#!/usr/bin/env python3
"""Small parser test; these values are synthetic and never reported as device data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from analyze_device import mappings

SAMPLE="""1000-2000 r-xp 00000000 00:00 1 /private/libs/libpng16.so.16.44.0
Rss:                  8 kB
Pss:                  4 kB
Private_Dirty:        0 kB
Shared_Clean:         8 kB
SwapPss:              0 kB
2000-3000 rw-p 00001000 00:00 1 /private/libs/libpng16.so.16.44.0
Rss:                  4 kB
Pss:                  4 kB
Private_Dirty:        4 kB
Shared_Clean:         0 kB
SwapPss:              0 kB
3000-4000 r-xp 00000000 00:00 2 /usr/lib/libc.so.6
Rss:                100 kB
Pss:                 50 kB
"""

with TemporaryDirectory() as temp:
    path=Path(temp)/"smaps"
    path.write_text(SAMPLE)
    result=mappings(path,"libpng16.so")
    assert result["lib_vma_count"]==2
    assert result["lib_Rss_kib"]==12 and result["lib_Pss_kib"]==8
    assert result["lib_Private_Dirty_kib"]==4
    assert result["lib_code_rss_kib"]==8 and result["lib_code_pss_kib"]==4
print("synthetic mapping parser PASS")
