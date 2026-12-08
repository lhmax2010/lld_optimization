#!/usr/bin/env python3
"""Isolated RE2 RPM pair using the existing read-only ARM GBS root."""
import argparse
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import psutil
import shutil
import signal
import subprocess
import time

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
PRIOR = WORKSPACE / "experiments/thinlto_public_perf/run_pair.py"
module_spec = importlib.util.spec_from_file_location("prior_pair", PRIOR)
prior = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(prior)
SOURCE = WORKSPACE / "experiments/thinlto_public_perf/inputs/source/re2"
DEPS = HERE / "deps-root"
SPEC = "re2.spec"
COMMON = '''export CPLUS_INCLUDE_PATH="/var/tmp/deps/usr/include${CPLUS_INCLUDE_PATH:+:$CPLUS_INCLUDE_PATH}"
export LIBRARY_PATH="/var/tmp/deps/usr/lib${LIBRARY_PATH:+:$LIBRARY_PATH}"
export PKG_CONFIG_PATH="/var/tmp/deps/usr/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
export LDFLAGS="$LDFLAGS -L/var/tmp/deps/usr/lib -Wl,--thinlto-jobs=1"
RE2_LTO_FLAGS=
%if 0%{?thinlto_experiment}
RE2_LTO_FLAGS=-flto=thin
%endif
'''


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def restore_deps():
    """Recreate only the private Abseil projection from pinned official RPMs."""
    expected = json.loads((HERE / "inputs/abseil-metadata.json").read_text())
    if (DEPS / "usr/include/absl").is_dir() and (DEPS / "usr/lib/libabsl_base.so").exists():
        return
    DEPS.mkdir(parents=True, exist_ok=True)
    for name in ("abseil-cpp", "abseil-cpp-devel"):
        rpm = HERE / "inputs" / Path(expected[name]["location"]).name
        assert sha(rpm) == expected[name]["sha256"], rpm
        producer = subprocess.Popen(["/usr/bin/rpm2cpio", str(rpm)], stdout=subprocess.PIPE)
        assert producer.stdout is not None
        consumer = subprocess.run(["/usr/bin/cpio", "-idm", "--quiet"], cwd=DEPS,
                                  stdin=producer.stdout, capture_output=True)
        producer.stdout.close()
        assert producer.wait() == 0 and consumer.returncode == 0, consumer.stderr
    assert (DEPS / "usr/lib/libabsl_base.so").exists()


def prepare():
    restore_deps()
    original = (SOURCE / SPEC).read_text()
    assert original.count("%build\n") == 1
    changed = original.replace("%build\n", "%build\n" + COMMON, 1)
    changed = changed.replace('CXXFLAGS="$RPM_OPT_FLAGS -Wall -pthread"',
                              'CXXFLAGS="$RPM_OPT_FLAGS -Wall -pthread $RE2_LTO_FLAGS"', 1)
    changed = changed.replace('LDFLAGS="$LDFLAGS -Wl,--as-needed -Wl,-z,relro,-z,now"',
                              'LDFLAGS="$LDFLAGS -Wl,--as-needed -Wl,-z,relro,-z,now $RE2_LTO_FLAGS"', 1)
    assert changed != original and changed.count("$RE2_LTO_FLAGS") == 2
    runs = HERE / "runs/re2_v2"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / "spec-switch.diff").write_text("".join(difflib.unified_diff(
        original.splitlines(keepends=True), changed.splitlines(keepends=True),
        fromfile="official/re2.spec", tofile="paired/re2.spec")))
    for variant in ("baseline", "thinlto"):
        side = runs / variant
        if side.exists():
            raise RuntimeError(f"refusing to overwrite {side}")
        top = side / "rpmbuild"
        for part in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS", "OTHER"):
            (top / part).mkdir(parents=True)
        for p in SOURCE.iterdir():
            if p.is_file():
                shutil.copy2(p, top / "SOURCES" / p.name)
        if not (top / "SOURCES/re2-20250812.tgz").exists():
            shutil.copy2(HERE / "inputs/re2-20250812.tgz", top / "SOURCES/re2-20250812.tgz")
        (top / "SOURCES" / SPEC).write_text(changed)
        (top / "SPECS" / SPEC).write_text(changed)
        tmp = side / "var-tmp"
        tmp.mkdir()
        shutil.copytree(DEPS, tmp / "deps", symlinks=True)
        host_tools = tmp / "host-tools"
        host_tools.mkdir()
        shutil.copy2(WORKSPACE / "experiments/thinlto_public_perf/host-tools/install",
                     host_tools / "install")
        (side / "inputs.json").write_text(json.dumps({
            "variant": variant,
            "original_srpm_sha256": sha(WORKSPACE / "experiments/thinlto_public_perf/inputs/srpm/re2-20250812-1.src.rpm"),
            "original_spec_sha256": hashlib.sha256(original.encode()).hexdigest(),
            "paired_spec_sha256": hashlib.sha256(changed.encode()).hexdigest(),
            "abseil_rpm_sha256": {p.name: sha(p) for p in sorted((HERE / "inputs").glob("abseil-cpp*.rpm"))},
            "sources_sha256": {p.name: sha(p) for p in sorted((top / "SOURCES").iterdir())},
        }, indent=2) + "\n")


def command(variant):
    cmd = prior.command("harfbuzz", variant)
    old = str(prior.HERE / "runs/harfbuzz" / variant)
    new = str(HERE / "runs/re2_v2" / variant)
    cmd = [arg.replace(old, new).replace("/harfbuzz.spec", "/re2.spec")
           for arg in cmd]
    # The read-only GBS RPM database predates Abseil. Its exact official RPM
    # payload is supplied in /var/tmp/deps, so skip only the stale rpmdb gate.
    cmd.insert(cmd.index("-ba"), "--nodeps")
    return cmd


def run(variant):
    side = HERE / "runs/re2_v2" / variant
    cmd = command(variant)
    (side / "command.json").write_text(json.dumps(cmd, indent=2) + "\n")
    start = time.monotonic()
    with (side / "build.log").open("wb") as output:
        proc = subprocess.Popen(["/usr/bin/strace", "-f", "-s", "8192", "-e", "execve",
                                 "-o", str(side / "execve.log"), *cmd],
                                stdout=output, stderr=subprocess.STDOUT,
                                start_new_session=True)
        peak_rss = 0
        try:
            while proc.poll() is None:
                if time.monotonic() - start > 1200:
                    raise TimeoutError("RE2 RPM build exceeded 20 minutes")
                try:
                    tree = [psutil.Process(proc.pid)] + psutil.Process(proc.pid).children(recursive=True)
                    peak_rss = max(peak_rss, sum(p.memory_info().rss for p in tree if p.is_running()))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
                time.sleep(0.1)
            code = proc.wait()
        except TimeoutError:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            code = 124
    rpms = sorted((side / "rpmbuild/RPMS").rglob("*.rpm"))
    result = {"package": "re2", "variant": variant, "exit_code": code,
              "elapsed_seconds": time.monotonic() - start,
              "peak_process_tree_rss_sum_bytes": peak_rss,
              "rpms": [{"path": str(p.relative_to(side)), "bytes": p.stat().st_size,
                        "sha256": sha(p)} for p in rpms]}
    (side / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("variant", nargs="?", choices=("baseline", "thinlto"))
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    else:
        if args.variant is None:
            parser.error("run requires variant")
        raise SystemExit(run(args.variant))
