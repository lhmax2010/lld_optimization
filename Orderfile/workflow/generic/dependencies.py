"""The exact interpreter, tools, transitive readers and input files used by a generation."""
from importlib.util import find_spec
from pathlib import Path
import re
import sys

from provenance import command, need, sha

HERE = Path(__file__).resolve().parent
VALIDATOR = HERE.parents[1]/"research/phase2/validator"


def fingerprint(path):
    resolved = path.resolve(strict=True)
    return {"path": str(path.absolute()), "resolved_path": str(resolved), "sha256": sha(resolved)}


def dependency_lock(data):
    modules = {f"generic/{p.name}": p for p in sorted(HERE.glob("*.py")) if not p.name.startswith("test_")}
    modules.update({f"validator/{p}": VALIDATOR/p for p in ("elf.py", "layout.py")})
    if data.strategy == "google":
        for p in ("cluster.py", "LICENSE"):
            modules[f"chromium/{p}"] = HERE.parent/"vendor/chromium"/p
    if data.proofs:
        modules["joint/dwarf_identity.py"] = HERE.parent/"joint_generation/dwarf_identity.py"
        spec = find_spec("elftools")
        need(spec is not None and spec.origin, "DWARF proof requires pyelftools")
        package = Path(spec.origin).parent
        for p in sorted(package.rglob("*.py")):
            modules[f"pyelftools/{p.relative_to(package).as_posix()}"] = p
    tools = {"python": {**fingerprint(Path(sys.executable)), "version": sys.version}}
    for key, path in (("llvm_profdata", data.profdata), ("lld", data.linker), ("readelf", data.readelf)):
        stdout = command([path, "--version"]).stdout
        if key in ("llvm_profdata", "lld"):
            need(re.search(r"\b22\.1\.8\b", stdout), "Phase 1 requires LLVM/LLD 22.1.8")
        tools[key] = {**fingerprint(path), "version": stdout.strip()}
    return {"schema": "generic-orderfile-dependency-lock-v1", "tools": tools,
            "modules": {label: fingerprint(path) for label, path in modules.items()},
            "inputs": {label: fingerprint(path) for label, path in sorted(data.files.items())}}
