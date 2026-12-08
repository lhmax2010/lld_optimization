#!/usr/bin/env python3
"""Record the executable identities actually bound into the isolated root."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("pair", here / "run_pair.py")
pair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pair)
cmd = pair.command("harfbuzz", "baseline")
cmd = cmd[:cmd.index("/emul/usr/bin/rpmbuild")]
items = {}
for name, in_root, on_host in [
    ("clang", "/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang",
     pair.ROOT / "emul/usr/bin/armv7l-tizen-linux-gnueabi-clang"),
    ("lld", "/usr/bin/ld.lld", pair.ROOT / "emul/usr/bin/ld.lld"),
]:
    result = subprocess.run(cmd + [in_root, "--version"], capture_output=True,
                            text=True, timeout=30)
    items[name] = {
        "path_in_build_root": in_root,
        "path_on_host": str(on_host),
        "sha256": hashlib.sha256(on_host.read_bytes()).hexdigest(),
        "version_exit": result.returncode,
        "version_output": result.stdout[:1000],
        "version_error": result.stderr[:300],
    }
(here / "analysis/toolchain.json").write_text(json.dumps(items, indent=2) + "\n")
print({k: (v["sha256"], v["version_output"].splitlines()[:1])
       for k, v in items.items()})
