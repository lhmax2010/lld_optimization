#!/usr/bin/env python3
"""Rebuild only unmodified ICF.cpp and relink LLD with the existing config."""
import json
from pathlib import Path
import shlex
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
ROOT = WORKSPACE / "experiments/ehabi_icf_fix"
SOURCE = ROOT / "source"
BUILD = ROOT / "build"
NINJA = ROOT / "build-tools/bin/ninja"
RAW = HERE / "raw"
RAW.mkdir(exist_ok=True)

original = subprocess.check_output(["git", "-C", str(SOURCE), "show", "HEAD:lld/ELF/ICF.cpp"])
parent_source = RAW / "ICF.parent.cpp"
parent_source.write_bytes(original)
database = json.loads((BUILD / "compile_commands.json").read_text())
entry, = (item for item in database if item["file"].endswith("/lld/ELF/ICF.cpp"))
obj = RAW / "ICF.cpp.o"  # Same archive member name; ar replaces the patched one.
compile_cmd = shlex.split(entry["command"])
compile_cmd[compile_cmd.index("-o") + 1] = str(obj)
compile_cmd[-1] = str(parent_source)
(RAW / "compile-command.json").write_text(json.dumps(compile_cmd, indent=2) + "\n")
with (RAW / "compile.log").open("w") as out:
    subprocess.run(compile_cmd, cwd=BUILD, stdout=out, stderr=subprocess.STDOUT, check=True)

archive = RAW / "liblldELF.parent.a"
shutil.copy2(BUILD / "lib/liblldELF.a", archive)
subprocess.run(["/usr/bin/ar", "r", str(archive), str(obj)], check=True, capture_output=True)
commands = subprocess.check_output([str(NINJA), "-C", str(BUILD), "-t", "commands", "bin/lld"], text=True)
link = commands.splitlines()[-1]
assert link.count("lib/liblldELF.a") == 1, "unexpected LLD link archive count"
link = link.replace("lib/liblldELF.a", str(archive))
assert link.count("-o bin/lld ") == 1
link = link.replace("-o bin/lld ", "-o " + str(RAW / "ld.lld.parent") + " ")
(RAW / "link-command.txt").write_text(link + "\n")
with (RAW / "link.log").open("w") as out:
    subprocess.run(["/bin/bash", "-c", link], cwd=BUILD, stdout=out, stderr=subprocess.STDOUT, check=True)
print(RAW / "ld.lld.parent")
