#!/usr/bin/env python3
"""Relink a separate LLD from the current candidate plus an exidx addend guard."""
import json
from pathlib import Path
import shlex
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
ROOT = WORKSPACE / "experiments/ehabi_icf_fix"
BUILD = ROOT / "build"
NINJA = ROOT / "build-tools/bin/ninja"
RAW = HERE / "raw"
RAW.mkdir(exist_ok=True)

source = (ROOT / "source/lld/ELF/ICF.cpp").read_text()
old = "if (!d || d->section != s)\n        return std::nullopt;"
new = """// ARM REL carries the PREL31 addend in the first word. An entry
      // starting inside the section does not describe the same range as
      // one starting at its beginning, even when unwind words match.
      if (!d || d->section != s || d->value != 0 ||
          (read32(ctx, exidx->content().data()) & 0x7fffffff) != 0)
        return std::nullopt;"""
assert source.count(old) == 1
corrected = source.replace(old, new, 1)
file = RAW / "ICF.corrected.cpp"
file.write_text(corrected)
database = json.loads((BUILD / "compile_commands.json").read_text())
entry, = (item for item in database if item["file"].endswith("/lld/ELF/ICF.cpp"))
obj = RAW / "ICF.cpp.o"
command = shlex.split(entry["command"])
command[command.index("-o") + 1] = str(obj)
command[-1] = str(file)
(RAW / "corrected-compile-command.json").write_text(json.dumps(command, indent=2) + "\n")
with (RAW / "corrected-compile.log").open("w") as out:
    subprocess.run(command, cwd=BUILD, stdout=out, stderr=subprocess.STDOUT, check=True)
archive = RAW / "liblldELF.corrected.a"
shutil.copy2(BUILD / "lib/liblldELF.a", archive)
subprocess.run(["/usr/bin/ar", "r", str(archive), str(obj)], check=True, capture_output=True)
commands = subprocess.check_output([str(NINJA), "-C", str(BUILD), "-t", "commands", "bin/lld"], text=True)
link = commands.splitlines()[-1]
assert link.count("lib/liblldELF.a") == 1
link = link.replace("lib/liblldELF.a", str(archive))
assert link.count("-o bin/lld ") == 1
link = link.replace("-o bin/lld ", "-o " + str(RAW / "lld.corrected") + " ")
(RAW / "corrected-link-command.txt").write_text(link + "\n")
with (RAW / "corrected-link.log").open("w") as out:
    subprocess.run(["/bin/bash", "-c", link], cwd=BUILD, stdout=out, stderr=subprocess.STDOUT, check=True)
corrected_dir = RAW / "corrected"
corrected_dir.mkdir(exist_ok=True)
target = corrected_dir / "ld.lld"
if not target.exists():
    target.symlink_to("../lld.corrected")
print(target)
