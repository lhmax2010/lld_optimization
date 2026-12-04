#!/usr/bin/env python3
"""Safe ICF fixed, bounded owner-user smoke checks on the authorized .25 device."""
from pathlib import Path
import subprocess
import re

OUT = Path(__file__).resolve().parent
DEVICE = "192.168.108.25:26101"
BASE = "/opt/usr/home/owner/media/lld-baseline-1247737-2c"
CASES = {
    "lwe-loader-smoke": f"timeout -k 2 20 {BASE}/loader_smoke /usr/lib/lwe/common/liblightweight-web-engine.common-impl.so",
    "nsjail-help": "timeout -k 2 10 /usr/bin/nsjail --help",
    "nsjail-basic": "timeout -k 2 10 /usr/bin/nsjail -Mo --chroot / --disable_proc --time_limit 5 -- /bin/echo BASELINE_NJ_OK",
}
for name, command in CASES.items():
    wrapper = command + "; rc=$?; printf '\\n@@RC=%d\\n' \"$rc\""
    proc = subprocess.run(["sdb", "-s", DEVICE, "shell", wrapper], capture_output=True, timeout=35)
    text = (proc.stdout + proc.stderr).decode(errors="replace")
    (OUT / (name + ".local.txt")).write_text(text)
    if proc.returncode or not re.search(r"^@@RC=0$", text.replace("\r", ""), re.M):
        raise SystemExit(name + ": failed")
    if name == "lwe-loader-smoke" and not ("PASS missing_library=expected_error" in text and text.count("PASS round=") == 3):
        raise SystemExit(name + ": missing loader oracle")
    if name == "nsjail-basic" and not ("BASELINE_NJ_OK" in text and "PIDs left: 0" in text):
        raise SystemExit(name + ": missing jail oracle")
    print(name + ": PASS")
