#!/usr/bin/env python3
"""Relink frozen candidate objects diagnostically; packaged RPMs remain untouched."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
from run_pair import HERE, command

TARGETS = {"libpng": ("libpng-1.6.44", "png_shared"),
           "json-c": ("json-c-0.18", "json-c"),
           "libwebp": ("libwebp-1.4.0", "webp")}


def main(package):
    buildname, target = TARGETS[package]
    side = HERE / "runs" / package / "thinlto"
    linkfile = side / "rpmbuild/BUILD" / buildname / "CMakeFiles" / (target + ".dir/link.txt")
    args = shlex.split(linkfile.read_text().strip())
    assert args[0].endswith("clang") and "-flto=thin" in args and "-o" in args
    output = "/home/abuild/rpmbuild/OTHER/backend-diagnostic.so"
    args[args.index("-o") + 1] = output
    args += ["-Wl,--save-temps", "-Wl,--thinlto-cache-dir=/home/abuild/rpmbuild/OTHER/backend-cache"]
    other = side / "rpmbuild/OTHER"
    (other / "backend-cache").mkdir(exist_ok=True)
    base = command(package, "thinlto")
    base = base[:base.index("/emul/usr/bin/rpmbuild")]
    cmd = [*base, "--chdir", "/home/abuild/rpmbuild/BUILD/" + buildname, *args]
    (side / "backend-command.json").write_text(json.dumps(cmd, indent=2)+"\n")
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    (side / "backend.log").write_bytes(result.stdout)
    files = [{"name": p.name, "bytes": p.stat().st_size} for p in sorted(other.glob("backend-diagnostic*")) if p.is_file()]
    cache = [{"name": p.name, "bytes": p.stat().st_size} for p in sorted((other / "backend-cache").iterdir()) if p.is_file()]
    summary = {"exit_code": result.returncode, "files": files,
               "index_bc_count": sum(x["name"].endswith(".index.bc") for x in files),
               "backend_object_count": sum(x["name"].startswith("llvmcache-") for x in cache),
               "cache": cache, "diagnostic_only": True}
    (side / "backend-summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(package, summary["exit_code"], summary["index_bc_count"], summary["backend_object_count"])
    return 0 if result.returncode == 0 and summary["index_bc_count"] and summary["backend_object_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
