"""File locks, canonical receipts and same-filesystem publication."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha_stream(stream):
    hasher = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        hasher.update(chunk)
    return hasher.hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return sha_stream(stream)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def artifact(root, receipt):
    path = root/receipt["path"]
    need(re.fullmatch("[0-9a-f]{64}", receipt["sha256"]) and path.is_file()
         and sha(path) == receipt["sha256"], f"artifact SHA256 mismatch: {path.name}")
    return path


def descriptor(path):
    return {"path": str(path.absolute()), "sha256": sha(path)}


def command(argv, *, cwd=None, input_text=None, seed=None):
    blocked = {"LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "LD_DEBUG", "LLVM_PROFILE_FILE"}
    env = {k: v for k, v in os.environ.items() if k not in blocked}
    env["LC_ALL"] = "C"
    if seed is not None:
        env["PYTHONHASHSEED"] = str(seed)
    result = subprocess.run([str(a) for a in argv], cwd=cwd, env=env, text=True, input=input_text, capture_output=True)
    need(result.returncode == 0, f"{Path(argv[0]).name} exit {result.returncode}: {result.stderr.strip()}")
    return result


def publish(staged, target, marker):
    if not target.exists():
        staged.rename(target)
        return
    need(target.is_dir() and not target.is_symlink() and (target/marker).is_file(),
         f"cannot replace unowned output {target}")
    # Exchange leaves the prior complete directory under the caller's temporary root.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    if rename(-100, os.fsencode(staged), -100, os.fsencode(target), 2):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(target))
