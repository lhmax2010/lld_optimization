"""Run the frozen Joint DWARF reader with Generic's ELF and validation primitives."""
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType

import identity
from provenance import need, sha

SOURCE = Path(__file__).resolve().parent.parent/"joint_generation/dwarf_identity.py"


def unused_catalog(*args, **kwargs):
    raise ValueError("DWARF adapter exposes the reader only")


def collect(query):
    # Keep the reader unchanged, and avoid loading the Joint experiment's
    # build/manifest code. Placement is verified in the Generic parent.
    shared = ModuleType("shared")
    shared.file_sha, shared.require = sha, need
    sys.modules["shared"] = shared
    identity.catalog = unused_catalog
    spec = importlib.util.spec_from_file_location("_frozen_joint_dwarf_reader", SOURCE)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    return {key: reader.dwarf_index(Path(query["elf"]), set(query["names"]), [query["root"]], inline=inline)
            for key, inline in (("subprograms", False), ("inline", True)) if key in query["read"]}


if __name__ == "__main__":
    print(json.dumps({role: collect(query) for role, query in json.load(sys.stdin).items()}))
