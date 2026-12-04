"""Read-only shared build manifests and pinned M6 code."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from types import ModuleType

HERE = Path(__file__).resolve().parent
WORKFLOW = HERE.parent
DSOS = ("libavcodec", "libavformat", "libavutil")
MISSING = ("UNKNOWN", "NOT_RECORDED")
FIXTURE = "SYNTHETIC_TEST_FIXTURE"
ASSET_INDEX = json.loads((HERE/"SHARED_ASSET_INDEX.json").read_text())
M6_COMMIT = ASSET_INDEX["autofdo_commit"]
ARMS = {"J3": ("ENTRY_NON_AUTOFDO", "google"), "J4": ("ENTRY_AUTOFDO", "google"),
        "J5": ("ENTRY_NON_AUTOFDO", "bp"), "J6": ("ENTRY_AUTOFDO", "bp"),
        "J7": ("NATIVE_TEMPORAL", "native")}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_id(value):
    require(isinstance(value, str) and re.fullmatch(r"(?:[0-9a-f]{2}){1,64}", value), "invalid Build ID")
    return value


def token(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.+@-]+", value)
            and value not in (".", ".."), "invalid manifest token")
    return value


def artifact(base, receipt):
    path = (base/receipt["path"]).resolve(strict=True)
    require(path.is_file() and file_sha(path) == receipt["sha256"], f"artifact hash mismatch: {path.name}")
    return path


def protected_output(path):
    path = path.resolve()
    require(any(p.name == "Orderfile" for p in path.parents) and not path.exists(),
            "output must be new and inside Orderfile/")
    return path


def git_bytes(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], timeout=25)


def m6_parser(repo):
    """Load the two pinned files directly from that Git object's bytes."""
    namespace = "_joint_m6_3f9962d"
    package = ModuleType(namespace)
    package.__path__ = []
    sys.modules[namespace] = package
    for name in ("common", "launch_layout"):
        path = f"workflow/afdo_wf/{name}.py"
        source = git_bytes(repo, "show", f"{M6_COMMIT}:{path}")
        require(hashlib.sha256(source).hexdigest() == ASSET_INDEX["assets"][path]["sha256"],
                f"M6 source SHA256 mismatch for {name}")
        module = ModuleType(f"{namespace}.{name}")
        module.__package__ = namespace
        sys.modules[module.__name__] = module
        exec(compile(source, f"M6:{path}", "exec"), module.__dict__)
    return module


def providers(base, config, *, allow_training_dwarf=False):
    require(set(config["providers"]) == set(DSOS), "three DSO providers required")
    result = {}
    for dso, saved in config["providers"].items():
        objects = {}
        use_dwarf = allow_training_dwarf and saved.get("identity_evidence") == "VERIFIED_DEBUG_ELF_DWARF_TU"
        for row in saved.get("objects", []):
            label = row["map_object"]
            tu = row["tu"]
            require(label not in objects and isinstance(tu, str) and tu not in MISSING and
                    not Path(tu).is_absolute() and ".." not in Path(tu).parts,
                    f"{dso}: duplicate object label or missing canonical TU")
            objects[label] = (artifact(base, row), row["sha256"], tu)
        require(objects or use_dwarf, f"{dso}: ET_REL closure absent")
        require(not use_dwarf or saved.get("symbols") and saved.get("source_roots"), f"{dso}: missing DWARF evidence")
        result[dso] = {"build_id": build_id(saved["build_id"]), "elf": artifact(base, saved["elf"]),
                       "map": None if use_dwarf else artifact(base, saved["map"]), "objects": objects,
                       "mode": "VERIFIED_DEBUG_ELF_DWARF_TU" if use_dwarf else "ET_REL_MAP_ELF_TU",
                       "source_roots": saved.get("source_roots", []),
                       "symbols": artifact(base, saved["symbols"]) if "symbols" in saved else None}
    require(len({item["build_id"] for item in result.values()}) == len(DSOS), "provider Build IDs overlap")
    return result
