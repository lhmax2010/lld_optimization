#!/usr/bin/env python3
"""Run bounded, paired RPM builds in an existing read-only Tizen GBS root."""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

import psutil

WORKSPACE = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ROOTS = {
    "nsjail": WORKSPACE / "experiments/relr_expansion/nsjail/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0",
    "libphonenumber": WORKSPACE / "experiments/build_env_recovery/attempt-02/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0",
    "lwe": WORKSPACE / "experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0",
}
SOURCE_DIRS = {
    "nsjail": WORKSPACE / "experiments/relr_expansion/inputs/nsjail-3.0.20210707-0.src",
    "libphonenumber": WORKSPACE / "experiments/build_env_recovery/attempt-02/sources/libphonenumber/packaging",
    "lwe": WORKSPACE / "experiments/relr_expansion/inputs/lightweight-web-engine-1.5.11-1.src",
}
SPECS = {"nsjail": "nsjail.spec", "libphonenumber": "libphonenumber.spec", "lwe": "lightweight-web-engine.spec"}


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def spec_with_switch(name, original):
    if name == "nsjail":
        needle = 'export CXXFLAGS="$CXXFLAGS -DTIZEN"\n'
        assert original.count('tar -xf kafel.tar.gz') == 1
        original = original.replace('tar -xf kafel.tar.gz', 'tar --no-same-owner -xf kafel.tar.gz', 1)
    elif name == "lwe":
        assert original.count('ninja -C %{out_tizen}') > 0
        original = original.replace('ninja -C %{out_tizen}', 'ninja -j1 -d keeprsp -C %{out_tizen}')
        needle = '%if 0%{?using_lto} == 0\nCFLAGS="$CFLAGS -fno-lto "\nCXXFLAGS="$CXXFLAGS -fno-lto "\n%endif\n'
    else:
        needle = 'cmake -DCMAKE_SKIP_RPATH=ON'
    switch = (
        'export LDFLAGS="$LDFLAGS -Wl,--thinlto-jobs=1"\n'
        '%if 0%{?thinlto_experiment}\n'
        'export CFLAGS="$CFLAGS -flto=thin"\n'
        'export CXXFLAGS="$CXXFLAGS -flto=thin"\n'
        'export LDFLAGS="$LDFLAGS -flto=thin"\n'
        '%endif\n'
    )
    assert original.count(needle) == 1
    if name == "lwe":
        return original.replace(needle, needle + switch, 1)
    return original.replace(needle, switch + needle, 1)


def prepare(name):
    root = ROOTS[name]
    source = SOURCE_DIRS[name]
    spec = SPECS[name]
    original = (source / spec).read_text()
    modified = spec_with_switch(name, original)
    package = HERE / name
    package.mkdir(parents=True, exist_ok=True)
    diff = ''.join(difflib.unified_diff(original.splitlines(keepends=True), modified.splitlines(keepends=True), fromfile='original/' + spec, tofile='experiment/' + spec))
    (package / "spec-switch.diff").write_text(diff)
    for side in ("baseline", "thinlto"):
        top = package / side / "rpmbuild"
        if top.exists():
            raise SystemExit(f"Refusing to overwrite {top}")
        for sub in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS", "OTHER"):
            (top / sub).mkdir(parents=True)
        for item in source.iterdir():
            if item.is_file():
                shutil.copy2(item, top / "SOURCES" / item.name)
        effective_spec = modified
        if name == "lwe" and side == "thinlto":
            patch = package / "enable-thinlto-main.patch"
            assert patch.is_file(), patch
            assert effective_spec.count('Source:        %{name}-%{version}.tar.gz\n') == 1
            assert effective_spec.count('%setup -q\n') == 1
            shutil.copy2(patch, top / "SOURCES" / patch.name)
            effective_spec = effective_spec.replace(
                'Source:        %{name}-%{version}.tar.gz\n',
                'Source:        %{name}-%{version}.tar.gz\nPatch9999:     enable-thinlto-main.patch\n', 1)
            effective_spec = effective_spec.replace(
                '%setup -q\n',
                '%setup -q\n%if 0%{?thinlto_experiment}\n%patch9999 -p1\n%endif\n', 1)
            (package / "effective-candidate-spec.diff").write_text(''.join(
                difflib.unified_diff(modified.splitlines(keepends=True), effective_spec.splitlines(keepends=True),
                                     fromfile='baseline/' + spec, tofile='thinlto/' + spec)))
        (top / "SOURCES" / spec).write_text(effective_spec)
        (top / "SPECS" / spec).write_text(effective_spec)
        (package / side / "var-tmp").mkdir()
        manifest = {"source_root": str(root), "original_spec_sha256": hashlib.sha256(original.encode()).hexdigest(),
                    "modified_spec_sha256": hashlib.sha256(effective_spec.encode()).hexdigest(),
                    "files": {p.name: sha(p) for p in sorted((top / "SOURCES").iterdir())}}
        (package / side / "inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")


def run(name, side):
    package = HERE / name
    out = package / side
    root = ROOTS[name]
    spec = SPECS[name]
    assert root.is_dir() and (out / "rpmbuild/SOURCES" / spec).is_file()
    command = [
        "/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
        "--unshare-net", "--unshare-pid", "--ro-bind", str(root), "/",
        "--bind", str(out / "rpmbuild"), "/home/abuild/rpmbuild",
        "--bind", str(out / "var-tmp"), "/var/tmp", "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/tmp", "--setenv", "HOME", "/home/abuild", "--setenv", "TMPDIR", "/tmp",
        "--setenv", "TAR_OPTIONS", "--no-same-owner",
        "/usr/bin/rpmbuild", "--define", "__make /usr/bin/make -j1 VERBOSE=1",
        "--define", "_smp_mflags -j1", "--define", "_srcdefattr (-,root,root)",
        "--define", "_topdir /home/abuild/rpmbuild", "--nosignature", "--target=armv7l-tizen-linux",
        "--define", "_build_create_debug 1",
    ]
    if side == "thinlto":
        command += ["--define", "thinlto_experiment 1"]
    command += ["-ba", "/home/abuild/rpmbuild/SOURCES/" + spec]
    (out / "command.json").write_text(json.dumps(command, indent=2) + "\n")
    start = time.monotonic()
    with (out / "build.log").open("wb") as log:
        traced = ["/usr/bin/strace", "-f", "-s", "4096", "-e", "execve", "-o", str(out / "execve.log"), *command]
        proc = subprocess.Popen(traced,
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        peak_rss_sum = 0
        peak_processes = 0
        try:
            while proc.poll() is None:
                timeout_seconds = 7200 if name == "lwe" else 3600
                if time.monotonic() - start > timeout_seconds:
                    raise subprocess.TimeoutExpired(command, timeout_seconds)
                try:
                    tree = [psutil.Process(proc.pid), *psutil.Process(proc.pid).children(recursive=True)]
                    rss_sum = sum(p.memory_info().rss for p in tree if p.is_running())
                    peak_rss_sum = max(peak_rss_sum, rss_sum)
                    peak_processes = max(peak_processes, len(tree))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
                time.sleep(0.1)
            code = proc.wait()
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            code = 124
    result = {"package": name, "side": side, "exit_code": code, "elapsed_seconds": time.monotonic() - start,
              "peak_process_tree_rss_sum_bytes": peak_rss_sum, "peak_process_count": peak_processes,
              "rss_note": "0.1 s process-tree sample; shared RSS counted once per process, so this is an upper-bound process sum, not cgroup memory. Short peaks can be missed.",
              "rpm": [{"path": str(p.relative_to(out)), "bytes": p.stat().st_size, "sha256": sha(p)}
                      for p in sorted((out / "rpmbuild/RPMS").rglob("*.rpm"))]}
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("package", choices=tuple(ROOTS))
    parser.add_argument("side", nargs="?", choices=("baseline", "thinlto"))
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.package)
    else:
        assert args.side
        raise SystemExit(run(args.package, args.side))
