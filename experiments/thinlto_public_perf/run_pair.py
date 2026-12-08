#!/usr/bin/env python3
"""Build bounded ARMv7l Public SRPM pairs in an existing read-only GBS root."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import psutil
import shutil
import signal
import subprocess
import time

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[1]
ROOT = Path(os.environ.get("THINLTO_GBS_ROOT", str(WORKSPACE / "experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0")))
PACKAGES = {"harfbuzz": "harfbuzz.spec", "ffmpeg": "ffmpeg.spec"}
TOOLCHAIN = "set(CMAKE_SYSTEM_NAME Linux)\nset(CMAKE_SYSTEM_PROCESSOR armv7l)\n"
SWITCH = '''export LDFLAGS="$LDFLAGS -Wl,--thinlto-jobs=1"
%if 0%{?thinlto_experiment}
export CFLAGS="$CFLAGS -flto=thin"
export CXXFLAGS="$CXXFLAGS -flto=thin"
export LDFLAGS="$LDFLAGS -flto=thin"
%endif
'''


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def prepare(name):
    source = HERE / "inputs" / "source" / name
    spec = PACKAGES[name]
    original = (source / spec).read_text()
    assert original.count("%build\n") == 1
    changed = original.replace("%build\n", "%build\n" + SWITCH, 1)
    if name == "harfbuzz":
        changed = changed.replace("%configure \
", "export PKG_CONFIG=/usr/bin/pkg-config\n%configure \
", 1)
    if name == "harfbuzz":
        changed = changed.replace("rm -rf %{buildroot}/%{_datadir}/gtk-doc", "rm -rf %{buildroot}/%{_datadir}/gtk-doc\nrm -f %{buildroot}/%{_bindir}/hb-view", 1)
    if name == "ffmpeg":
        # FFmpeg configures in %prep; apply the same controlled switch there.
        changed = original.replace("./configure \
", SWITCH + "./configure --enable-cross-compile --arch=arm --target-os=linux \
", 1)
        assert changed != original
        changed = changed.replace("%build\n", "sed -i 's@^BIN2C = $(BIN2CEXE)@BIN2C = /usr/bin/qemu-arm-static -L / $(BIN2CEXE)@' ffbuild/common.mak\n\n%build\n", 1)
    out = HERE / "runs" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "spec-switch.diff").write_text("".join(difflib.unified_diff(
        original.splitlines(keepends=True), changed.splitlines(keepends=True),
        fromfile="original/" + spec, tofile="paired/" + spec)))
    for variant in ("baseline", "thinlto"):
        side = out / variant
        if side.exists():
            raise RuntimeError(f"refusing to overwrite existing {side}")
        top = side / "rpmbuild"
        for sub in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS", "OTHER"):
            (top / sub).mkdir(parents=True)
        for item in source.iterdir():
            if item.is_file():
                shutil.copy2(item, top / "SOURCES" / item.name)
        (top / "SOURCES" / spec).write_text(changed)
        (top / "SPECS" / spec).write_text(changed)
        (side / "var-tmp").mkdir()
        if name == "ffmpeg":
            tools = side / "var-tmp/host-tools"
            tools.mkdir()
            shutil.copy2(HERE / "host-tools/install", tools / "install")
        (side / "inputs.json").write_text(json.dumps({
            "package": name, "variant": variant, "root": str(ROOT),
            "original_spec_sha256": hashlib.sha256(original.encode()).hexdigest(),
            "paired_spec_sha256": hashlib.sha256(changed.encode()).hexdigest(),
            "sources_sha256": {p.name: digest(p) for p in sorted((top / "SOURCES").iterdir())},
        }, indent=2) + "\n")


def command(name, variant):
    side = HERE / "runs" / name / variant
    spec = PACKAGES[name]
    emul_usr = ROOT / "emul/usr"
    cmd = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
           "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOT), "/",
           "--tmpfs", "/emul/usr",
           "--ro-bind", str(emul_usr / "bin"), "/emul/usr/bin",
           "--ro-bind", str(emul_usr / "lib"), "/emul/usr/lib",
           "--ro-bind", str(emul_usr / "lib64"), "/emul/usr/lib64",
           "--ro-bind", str(emul_usr / "armv7l-tizen-linux-gnueabi"), "/emul/usr/armv7l-tizen-linux-gnueabi",
           "--ro-bind", str(ROOT / "usr/share"), "/emul/usr/share",
           "--ro-bind", str(emul_usr / "bin/bash"), "/bin/bash",
           "--ro-bind", str(emul_usr / "bin/bsdtar"), "/bin/tar",
           "--ro-bind", str(emul_usr / "bin/bzip2"), "/bin/bzip2",
           "--ro-bind", str(emul_usr / "bin/gzip"), "/bin/gzip",
           "--ro-bind", str(emul_usr / "bin/xz"), "/bin/xz",
           "--ro-bind", str(emul_usr / "bin/patch"), "/bin/patch",
           "--ro-bind", str(emul_usr / "bin/cmake"), "/usr/bin/cmake",
           "--ro-bind", str(emul_usr / "bin/make"), "/usr/bin/make",
           "--ro-bind", str(emul_usr / "bin/ld.lld"), "/usr/bin/ld.lld",
           "--ro-bind", str(emul_usr / "bin/ld"), "/usr/bin/ld",
           "--ro-bind", str(HERE / "host-tools/pkg-config"), "/usr/bin/pkg-config",
           "--ro-bind", str(ROOT / "emul/usr/lib/rpm/elfdeps"), "/usr/lib/rpm/elfdeps",
           "--ro-bind", str(HERE / "host-tools/cmp"), "/usr/bin/cmp",
           "--ro-bind", "/usr/bin/qemu-arm-static", "/usr/bin/qemu-arm-static",
           "--ro-bind", "/usr/bin/busybox", "/usr/bin/toybox",
           "--bind", str(side / "rpmbuild"), "/home/abuild/rpmbuild",
           "--bind", str(side / "var-tmp"), "/var/tmp", "--proc", "/proc", "--dev", "/dev",
           "--tmpfs", "/tmp", "--setenv", "HOME", "/home/abuild", "--setenv", "TMPDIR", "/tmp",
           "--setenv", "PATH", "/var/tmp/host-tools:/emul/usr/bin:/usr/bin:/bin",
           "--setenv", "TAR_OPTIONS", "--no-same-owner", "/emul/usr/bin/rpmbuild",
           "--define", "__make /emul/usr/bin/make -j1 VERBOSE=1",
           "--define", "_smp_mflags -j1", "--define", "jobs 1",
           "--define", "_srcdefattr (-,root,root)",
           "--define", "_topdir /home/abuild/rpmbuild",
           "--define", "_build x86_64-pc-linux-gnu",
           "--nosignature", "--target=armv7l-tizen-linux", "--define", "_build_create_debug 1"]
    if variant == "thinlto":
        cmd += ["--define", "thinlto_experiment 1"]
    cmd += ["-ba", "/home/abuild/rpmbuild/SOURCES/" + spec]
    return cmd


def run(name, variant):
    side = HERE / "runs" / name / variant
    assert ROOT.is_dir() and (side / "rpmbuild/SOURCES" / PACKAGES[name]).is_file()
    cmd = command(name, variant)
    (side / "command.json").write_text(json.dumps(cmd, indent=2) + "\n")
    trace = ["/usr/bin/strace", "-f", "-s", "8192", "-e", "execve", "-o", str(side / "execve.log"), *cmd]
    start = time.monotonic()
    with (side / "build.log").open("wb") as out:
        proc = subprocess.Popen(trace, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        peak_rss_sum = peak_count = 0
        timeout_s = 3600 if name == "ffmpeg" else 2400
        try:
            while proc.poll() is None:
                if time.monotonic() - start > timeout_s:
                    raise subprocess.TimeoutExpired(cmd, timeout_s)
                try:
                    parent = psutil.Process(proc.pid)
                    tree = [parent, *parent.children(recursive=True)]
                    rss_sum = sum(p.memory_info().rss for p in tree if p.is_running())
                    peak_rss_sum = max(peak_rss_sum, rss_sum)
                    peak_count = max(peak_count, len(tree))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
                time.sleep(0.1)
            exit_code = proc.wait()
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            exit_code = 124
    rpms = sorted((side / "rpmbuild/RPMS").rglob("*.rpm"))
    result = {"package": name, "variant": variant, "exit_code": exit_code,
              "elapsed_seconds": time.monotonic() - start,
              "peak_process_tree_rss_sum_bytes": peak_rss_sum,
              "peak_process_count": peak_count,
              "rss_note": "0.1s sampled process-tree sum; shared pages double counted and short peaks may be missed",
              "rpms": [{"path": str(p.relative_to(side)), "bytes": p.stat().st_size, "sha256": digest(p)} for p in rpms]}
    (side / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    return exit_code


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("prepare", "run"))
    ap.add_argument("package", choices=tuple(PACKAGES))
    ap.add_argument("variant", nargs="?", choices=("baseline", "thinlto"))
    args = ap.parse_args()
    if args.action == "prepare":
        prepare(args.package)
    else:
        if not args.variant:
            ap.error("run requires baseline or thinlto")
        raise SystemExit(run(args.package, args.variant))
