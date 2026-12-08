#!/usr/bin/env python3
"""Small ARMv7 codegen comparison in the existing isolated compiler root."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
module_spec = importlib.util.spec_from_file_location("re2_pair", WORKSPACE / "experiments/overnight_2026_12_08/task_b/run_pair.py")
pair = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(pair)
side = HERE / "run"
(side / "rpmbuild").mkdir(parents=True, exist_ok=True)
tmp = side / "var-tmp"
tmp.mkdir(exist_ok=True)
shutil.copy2(HERE / "tune_sample.c", tmp / "tune_sample.c")
prefix = pair.command("baseline")
old = str(pair.HERE / "runs/re2_v2/baseline")
prefix = [item.replace(old, str(side)) for item in prefix]
prefix = prefix[:prefix.index("/emul/usr/bin/rpmbuild")]
results = {}
for tune in ("cortex-a8", "cortex-a9", "cortex-a72"):
    flags = ("-target armv7l-tizen-linux-gnueabi -march=armv7-a "
             f"-mtune={tune} -mfpu=neon -mfloat-abi=softfp -mthumb -Os")
    command = (f"/emul/usr/bin/clang {flags} -S /var/tmp/tune_sample.c "
               f"-o /var/tmp/{tune}.s && /emul/usr/bin/clang {flags} "
               f"-c /var/tmp/tune_sample.c -o /var/tmp/{tune}.o")
    run = subprocess.run(prefix + ["/bin/bash", "-c", command],
                         capture_output=True, text=True, timeout=60)
    if run.returncode == 0:
        shutil.copy2(tmp / f"{tune}.s", HERE / f"{tune}.s")
        shutil.copy2(tmp / f"{tune}.o", HERE / f"{tune}.o")
    results[tune] = {"exit_code": run.returncode, "stderr": run.stderr,
                     "command": command}
(HERE / "result.json").write_text(json.dumps(results, indent=2) + "\n")
print(json.dumps(results, indent=2))
