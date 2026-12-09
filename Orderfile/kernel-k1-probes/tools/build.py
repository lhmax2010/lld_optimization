"""Run a single ARMv7l K1 probe through GBS with the caller's matching SDK."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

from guest_checks import sdk_digest_rows
from sdk_host_check import verify_sdk_on_host
from support import (PACKAGE, config_profile, dist_name, locks_in_order, need, out,
                     resources, rpm_extract, run, sha, sums, tree, untar, verify_tree, write)
from validate import inspect_module, inspect_temporal

MODES = ("module", "temporal")
VERSION = "6.12.80"
ARCH = "armv7l"
SDK_NAME = "arm-rpi4-linux-kernel-devel"
SDK_FORMAT = r"%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n%{FILEDIGESTALGO}\n[%{FILENAMES}\t%{FILEDIGESTS}\n]"
HEADER = re.compile(r"arm-rpi4-linux-kernel-devel-6\.12\.80-([A-Za-z0-9_.+~]+)\.armv7l")
PATH = re.compile(r"/[A-Za-z0-9_./+@-]+")
RECEIPT = "source-inputs.sha256"
PAYLOAD = (
    "guest/environment.sh", "guest/module.sh", "tools/guest_checks.py",
    "fixtures/module-AB.order", "fixtures/module-BA.order",
    "fixtures/module/Kbuild", "fixtures/module/left.c", "fixtures/module/right.c", "fixtures/module/workload.h",
)


def checked_path(path, exists=True):
    path = path.expanduser().resolve(strict=exists)
    need(PATH.fullmatch(str(path)), "path is not compatible with GBS/Kbuild")
    return path


def source_identity(source):
    mk = source / "Makefile"
    parts = dict(re.findall(r"^(VERSION|PATCHLEVEL|SUBLEVEL)\s*=\s*(\d+)\s*$", mk.read_text(), re.M))
    need(tuple(parts.get(name) for name in ("VERSION", "PATCHLEVEL", "SUBLEVEL")) == ("6", "12", "80") and
         (source / "arch/arm/Makefile").is_file() and (source / "scripts/Makefile.modfinal").is_file(),
         "expected a Linux 6.12.80 source tree with ARM Kbuild")
    commit = out(["git", "--no-replace-objects", "-C", source, "rev-parse", "HEAD"])
    return {"git_head": commit, "kernel_version": VERSION, "makefile_sha256": sha(mk)}


def sdk_identity(path, expected):
    need(re.fullmatch("[a-f0-9]{64}", expected) and sha(path) == expected, "SDK RPM SHA256 mismatch")
    query = run(["rpm", "-qp", "--qf", SDK_FORMAT, path], stdout=subprocess.PIPE)
    header = query.stdout
    lines = header.decode().splitlines()
    matched = HEADER.fullmatch(lines[0] if lines else "")
    need(matched and len(lines) > 2 and any(line.split("\t", 1)[-1] for line in lines[2:]),
         "expected the matching arm-rpi4-linux-kernel-devel 6.12.80 armv7l RPM")
    files = {line.split("\t", 1)[0] for line in lines[2:]}
    roots = [str(Path(name).parent) for name in files if name.endswith("/Module.symvers")
             and all(str(Path(name).parent / target) in files for target in
                     ("Makefile", "include/config/auto.conf"))]
    need(len(roots) == 1 and PATH.fullmatch(roots[0]) and ".." not in Path(roots[0]).parts and
         Path(roots[0]).as_posix() == roots[0], "SDK RPM lacks a unique prepared Kbuild directory")
    return {"nevra": lines[0], "release": matched[1], "guest_sdk": roots[0], "rpm_sha256": expected,
            "header_sha256": hashlib.sha256(header).hexdigest(),
            "recheck_digests": sdk_digest_rows(header, roots[0])}


def spec_text(mode, sdk, jobs, files):
    package = "orderfile-k1-" + mode
    numbers = list(enumerate(sorted(files), 100))
    source = "\n".join(f"Source{i}: {name}" for i, name in numbers)
    copies = "\n".join(f'cp "%{{SOURCE{i}}}" "k1-input/{name}"' for i, name in numbers)
    return f"""Name: {package}
Version: {VERSION}
Release: 0
Summary: Isolated Kernel K1 probe evidence
License: GPL-2.0-only
ExclusiveArch: {ARCH}
BuildRequires: {SDK_NAME} = {VERSION}-{sdk["release"]}
BuildRequires: python3
BuildRequires: bc
BuildRequires: bison
BuildRequires: flex
BuildRequires: elfutils
BuildRequires: dwarves
{source}

%description
Kernel K1 research artifacts under an isolated evidence path.

%prep
%setup -q -c -T
mkdir k1-input
{copies}
python3 -B k1-input/guest_checks.py sources k1-input {RECEIPT}

%build
bash "$PWD/k1-input/module.sh" "$PWD/k1-input" {mode} {jobs} 1 {sdk["guest_sdk"]}

%install
mkdir -p "%{{buildroot}}/usr/share/{package}"
tar -cf "%{{buildroot}}/usr/share/{package}/evidence.tar" -C evidence .

%files
/usr/share/{package}/evidence.tar
"""


def stage(work, root, profile, mode, sdk, jobs):
    staging = work / "source"
    packaging = staging / "packaging"
    packaging.mkdir(parents=True)
    for name in PAYLOAD:
        source = PACKAGE / name
        shutil.copyfile(source, packaging / source.name)
    (packaging / "sdk-query.txt").write_text(SDK_FORMAT)
    (packaging / "sdk-header.sha256").write_text(sdk["header_sha256"] + "\n")
    payload = tree(packaging)
    (packaging / RECEIPT).write_text(sums(payload))
    spec = packaging / "k1.spec"
    spec.write_text(spec_text(mode, sdk, jobs, [*payload, RECEIPT]))
    defs = ["--define", "_toolchain_override clang", "--define", f"_smp_mflags -j{jobs}"]
    nvr = out(["rpmspec", "--target", ARCH, *defs, "-q", "--srpm", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}", spec])
    need(nvr == f"orderfile-k1-{mode}-{VERSION}-0", "unexpected research RPM NVR")
    run(["git", "init", "-q", staging])
    run(["git", "-C", staging, "add", "-f", "packaging"])
    run(["git", "-C", staging, "-c", "user.name=K1 Research", "-c", "user.email=k1@localhost",
         "-c", "commit.gpgsign=false", "commit", "-qm", "Stage K1 probe inputs"])
    inventory = tree(packaging)
    for name, digest in inventory.items():
        blob = run(["git", "-C", staging, "show", f"HEAD:packaging/{name}"], stdout=subprocess.PIPE).stdout
        need(hashlib.sha256(blob).hexdigest() == digest, "GBS staging Git and Source bytes differ")
    source = root / "local/sources" / dist_name(profile) / nvr
    shutil.copytree(packaging, source)
    need(tree(source) == inventory, "GBS local/sources inventory differs")
    return staging, nvr, defs, inventory


def check_sources(inventory, evidence):
    got = evidence / RECEIPT
    need(sha(got) == inventory[RECEIPT] and got.read_text() == sums({
        name: digest for name, digest in inventory.items() if name not in ("k1.spec", RECEIPT)
    }), "GBS guest Source receipt differs")


def run_worker(argv, cwd, log, timeout):
    with log.open("x") as sink:
        proc = subprocess.Popen(["timeout", "--kill-after=10", str(timeout), *argv],
                                cwd=cwd, stdout=sink, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = proc.wait()
        except BaseException:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait()
            raise
    need(code == 0, f"GBS returned {code}. See the private build log.")


def build(args, root, source, cfg, sdk_path, sdk, identity, gbs, *, plan=False):
    work = root / "k1-probe"
    work.mkdir(mode=0o700)
    actual, profile = config_profile(cfg, work)
    staging, nvr, defs, inventory = stage(work, root, profile, args.mode, sdk, args.jobs)
    repo = work / "sdk-repo"
    argv = [gbs, "-c", actual, "build", "-P", profile, "-A", ARCH, "-B", root,
            "--include-all", "--style", "tar", "--threads", "1", "--disable-debuginfo", *defs, "-R", repo]
    if plan:
        return {"status": "PLAN_ONLY", "mode": args.mode, "sources": inventory,
                "sdk": sdk, "gbs_argv_template": [str(value) for value in argv]}
    repo.mkdir()
    copied = repo / (sdk["nevra"] + ".rpm")
    shutil.copyfile(sdk_path, copied)
    need(sha(copied) == sdk["rpm_sha256"], "SDK changed during staging")
    run(["createrepo_c", "--quiet", repo])
    actual_sha = sha(actual)
    inputs = {**identity, "gbs_config_sha256": sha(cfg), "effective_gbs_config_sha256": actual_sha,
              "gbs_version": out([gbs, "--version"]), "gbs_sha256": sha(gbs),
              "sdk": sdk, "sources": inventory, "delivery_manifest_sha256": sha(PACKAGE / "SHA256SUMS"),
              "argv": list(map(str, argv))}
    write(work / "INPUTS.json", inputs)
    run_worker(list(map(str, argv)), staging, work / "gbs.log", args.timeout)
    need(source_identity(source) == identity and sha(cfg) == inputs["gbs_config_sha256"] and
         sha(actual) == actual_sha and sha(copied) == sdk["rpm_sha256"], "build inputs changed")
    dist = dist_name(profile)
    candidates = sorted((root / "local/repos" / dist / ARCH / "RPMS").glob(nvr + ".*.rpm"))
    need(len(candidates) == 1 and out(["rpm", "-qp", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}", candidates[0]])
         == nvr + "." + ARCH, "missing or unexpected GBS evidence RPM")
    rpm, = candidates
    extracted = work / "rpm-payload"
    rpm_extract(rpm, extracted)
    result = work / "publish"
    result.mkdir()
    package = "orderfile-k1-" + args.mode
    evidence = result / "evidence"
    untar(extracted / "usr/share" / package / "evidence.tar", evidence)
    check_sources(inventory, evidence)
    need((evidence / "sdk-header.sha256").read_text().strip() == sdk["header_sha256"], "actual SDK header differs")
    buildconfs = sorted(root.glob(f"local/BUILD-ROOTS/scratch.{ARCH}.*/{dist}.conf"))
    need(len(buildconfs) == 1 and buildconfs[0].is_file(), "missing effective GBS buildconf")
    sdk_receipt = verify_sdk_on_host(sdk, evidence, buildconfs[0].parent, use_sudo=args.sdk_host_sudo)
    write(work / "SDK_INTEGRITY.json", sdk_receipt)
    checks = (inspect_module if args.mode == "module" else inspect_temporal)(evidence)
    for file in (rpm, staging / "packaging/k1.spec", work / "INPUTS.json", work / "gbs.log"):
        shutil.copyfile(file, result / file.name)
    shutil.copyfile(buildconfs[0], result / "build.conf")
    write(result / "VALIDATION.json", {"status": "PASS", "mode": args.mode,
                                        "sdk_integrity": sdk_receipt,
                                        "buildconf_sha256": sha(result / "build.conf"), **checks})
    (result / "SHA256SUMS").write_text(sums(tree(result)))
    final = root / "result"
    need(not final.exists(), "result destination already exists")
    result.rename(final)
    return {"status": "PASS", "mode": args.mode, "result": str(final)}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    for option in ("kernel-src", "gbs-config", "sdk-rpm", "build-root"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--sdk-sha256", required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--sdk-host-sudo", action="store_true",
                        help="use sudo -n for read-only digest rechecks of deferred SDK files")
    parser.add_argument("--shared-lock", type=Path, action="append", default=[],
                        help="optional existing lock, repeat in the site's established acquisition order")
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    need(1 <= args.jobs <= (os.cpu_count() or 1) and args.timeout >= 30, "invalid jobs or timeout")
    verify_tree(PACKAGE, PACKAGE / "SHA256SUMS", omit={"SHA256SUMS"})
    source, cfg, sdk_file = map(checked_path, (args.kernel_src, args.gbs_config, args.sdk_rpm))
    config_digest = sha(cfg)
    root = checked_path(args.build_root, exists=False)
    need(not root.exists() and root.parent.is_dir() and not root.is_relative_to(source) and
         not root.is_relative_to(PACKAGE), "use a new independent GBS root under an existing directory")
    sdk = sdk_identity(sdk_file, args.sdk_sha256)
    identity = source_identity(source)
    gbs_path = shutil.which("gbs")
    need(gbs_path, "GBS is not installed")
    gbs = checked_path(Path(gbs_path))
    if args.plan:
        with TemporaryDirectory(prefix="k1-probe-plan-", dir=root.parent) as temporary:
            receipt = build(args, Path(temporary), source, cfg, sdk_file, sdk, identity, gbs, plan=True)
    else:
        for tool in ("createrepo_c", "rpm2cpio", "cpio", "pgrep", "timeout"):
            need(shutil.which(tool), f"host dependency unavailable: {tool}")
        locks = [checked_path(path) for path in args.shared_lock]
        need(len(set(locks)) == len(locks) and all(path.is_file() for path in locks), "invalid shared lock files")
        with locks_in_order(locks):
            observation = resources([root.parent])
            need(sha(cfg) == config_digest, "GBS config changed during preflight")
            root.mkdir(mode=0o700)
            write(root / "RESOURCE_PREFLIGHT.json", observation)
            write(root / "STATE.json", {"mode": args.mode, "status": "STARTED"})
            try:
                receipt = build(args, root, source, cfg, sdk_file, sdk, identity, gbs)
            except BaseException:
                write(root / "STATE.json", {"mode": args.mode, "status": "FAILED"})
                raise
            write(root / "STATE.json", {"mode": args.mode, "status": "PUBLISHED"})
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"K1 probe: {error}")
