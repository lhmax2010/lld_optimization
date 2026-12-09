"""Run a single ARMv7l K1 probe through GBS with the caller's matching SDK."""

import argparse
from configparser import ConfigParser
from contextlib import contextmanager
import fcntl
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
from sdk_host_check import archive_buildconf, verify_sdk_on_host
from support import (PACKAGE, config_profile, dist_name, locks_in_order, need, out, read,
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
LEGACY_MANIFEST = "ab2c94465ee5ee336efe83034692f1adbfba50cb45951a4bb0392f500728cc1c"
RESUME_MANIFEST = "887c391f48c3ac79911cf8d559c2aa5c06d8c32236cef6a2f16996e80ffccdea"
ANSI_SGR = re.compile(r"\x1b\[[0-9;:]*m")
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


def recorded_source_identity(inputs):
    identity = {key: inputs[key] for key in ("git_head", "kernel_version", "makefile_sha256")}
    need(identity["kernel_version"] == VERSION and
         re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", identity["git_head"]) and
         re.fullmatch(r"[a-f0-9]{64}", identity["makefile_sha256"]), "invalid recorded Kernel source identity")
    return identity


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
    staging, _, defs, inventory = stage(work, root, profile, args.mode, sdk, args.jobs)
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
    write(work / "GBS_COMPLETE.json", completion_receipt(work, args.mode))
    need(source_identity(source) == identity and sha(sdk_path) == sdk["rpm_sha256"], "build inputs changed")
    return finish(args, root, profile, cfg, sdk, identity)


def completion_receipt(work, mode):
    return {"mode": mode, "exit_code": 0, "inputs_sha256": sha(work / "INPUTS.json"),
            "gbs_log_sha256": sha(work / "gbs.log")}


def confirm_completed(root, work, mode, repo, manifest):
    marker = work / "GBS_COMPLETE.json"
    receipt = completion_receipt(work, mode)
    if marker.exists():
        need(read(marker) == receipt, "GBS completion receipt or original input/log hash differs")
        return receipt | {"source": "OBSERVED_GBS_EXIT"}

    # The frozen integrity runner did not record the exit code before archiving.
    need(manifest == LEGACY_MANIFEST and read(root / "STATE.json") == {"mode": mode, "status": "FAILED"},
         "no completed GBS checkpoint for this probe")
    raw = (work / "gbs.log").read_bytes()
    need(hashlib.sha256(raw).hexdigest() == receipt["gbs_log_sha256"], "original GBS log changed during validation")
    normalized = ANSI_SGR.sub("", raw.decode("utf-8", errors="replace"))
    need("\x1b" not in normalized, "non-SGR terminal escape in legacy GBS log")
    lines = normalized.splitlines()
    summaries = [i for i, line in enumerate(lines) if line == "info: *** Build Status Summary ***"]
    need(len(summaries) == 1, "missing or ambiguous legacy GBS success summary")
    head, tail = lines[:summaries[0]], lines[summaries[0] + 1:]
    need(head.count("info: finished building orderfile-k1-" + mode) == 1 and
         tail.count("=== Total succeeded built packages: (1) ===") == 1 and
         tail.count("info: generated RPM packages can be found from local repo:") == 1 and
         any(line.strip() == str(repo) for line in tail) and
         not any(re.search(r"^\s*(?:error:|=== .*failed|.* failed \"build )", line, re.I) for line in lines),
         "legacy GBS log does not prove a successful build for this probe and root")
    return {"mode": mode, "source": "FROZEN_INTEGRITY_GBS_SUCCESS_LOG",
            "inputs_sha256": receipt["inputs_sha256"], "gbs_log_sha256": receipt["gbs_log_sha256"]}


def finish(args, root, profile, cfg, sdk, identity):
    work = root / "k1-probe"
    inputs = read(work / "INPUTS.json")
    manifest = inputs["delivery_manifest_sha256"]
    need(manifest in (LEGACY_MANIFEST, RESUME_MANIFEST, sha(PACKAGE / "SHA256SUMS")),
         "unrecognized probe delivery manifest")
    dist = dist_name(profile)
    package = "orderfile-k1-" + args.mode
    nvr = f"{package}-{VERSION}-0"
    repo = root / "local/repos" / dist / ARCH / "RPMS"
    completion = confirm_completed(root, work, args.mode, repo, manifest)
    need(inputs == read(work / "INPUTS.json"), "original build inputs changed during validation")
    packaging = work / "source/packaging"
    inventory = inputs["sources"]
    status, provenance = "PASS", {}
    if identity is None:
        need(args.resume_artifacts_only, "explicit artifact-only resume is required without Kernel source verification")
        status = "PASS_ARTIFACT_CHECKS"
        provenance = {"provenance": {"status": "INCOMPLETE", "source_reverification": "UNAVAILABLE",
                                     "recorded_kernel_identity": recorded_source_identity(inputs),
                                     "original_gbs_config": "VERIFIED" if cfg else "NOT_REVERIFIED",
                                     "original_gbs_config_sha256": inputs["gbs_config_sha256"]}}
    else:
        need(cfg is not None and all(inputs[key] == value for key, value in identity.items()),
             "original Kernel source identity or config changed")
    need(inputs["sdk"] == sdk and re.fullmatch(r"[a-f0-9]{64}", inputs["gbs_config_sha256"]) and
         (cfg is None or inputs["gbs_config_sha256"] == sha(cfg)) and
         inputs["effective_gbs_config_sha256"] == sha(work / "gbs.conf") and
         sha(work / "sdk-repo" / (sdk["nevra"] + ".rpm")) == sdk["rpm_sha256"], "original build inputs changed")
    need(tree(packaging) == tree(root / "local/sources" / dist / nvr) == inventory,
         "retained Source inventory changed")
    for filename, expected in (("INPUTS.json", completion["inputs_sha256"]),
                               ("gbs.log", completion["gbs_log_sha256"]),
                               ("k1.spec", inventory["k1.spec"])):
        compare_old_archive(work, filename, expected)
    candidates = sorted(repo.glob(nvr + ".*.rpm"))
    need(len(candidates) == 1 and candidates[0].name == nvr + "." + ARCH + ".rpm" and
         not candidates[0].is_symlink() and candidates[0].resolve().is_relative_to(root),
         "missing or unexpected GBS evidence RPM")
    rpm, = candidates
    workers = sorted((root / "local/BUILD-ROOTS").glob(f"scratch.{ARCH}.*"))
    need(len(workers) == 1, "missing or ambiguous retained GBS worker")
    worker, = workers
    final = root / "result"
    need(not final.exists() and not final.is_symlink(), "result destination already exists")
    with TemporaryDirectory(prefix=".post-build-", dir=work) as temporary:
        stage_dir = Path(temporary)
        result = stage_dir / "result"
        result.mkdir()
        snapshot = result / rpm.name
        shutil.copyfile(rpm, snapshot)
        rpm_sha = sha(snapshot)
        compare_old_archive(work, rpm.name, rpm_sha)
        need(out(["rpm", "-qp", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}", snapshot]) == nvr + "." + ARCH,
             "unexpected evidence RPM identity")
        extracted = stage_dir / "rpm-payload"
        rpm_extract(snapshot, extracted)
        evidence = result / "evidence"
        untar(extracted / "usr/share" / package / "evidence.tar", evidence)
        check_sources(inventory, evidence)
        need((evidence / "sdk-header.sha256").read_text().strip() == sdk["header_sha256"], "actual SDK header differs")
        sdk_receipt = verify_sdk_on_host(sdk, evidence, worker, use_sudo=args.sdk_host_sudo)
        write(work / "SDK_INTEGRITY.json", sdk_receipt)
        checks = (inspect_module if args.mode == "module" else inspect_temporal)(evidence)
        buildconf = archive_buildconf(worker, dist, result / "build.conf", allow_sudo=args.host_archive_sudo)
        for file in (packaging / "k1.spec", work / "INPUTS.json", work / "gbs.log"):
            shutil.copyfile(file, result / file.name)
        need(sha(result / "INPUTS.json") == completion["inputs_sha256"] and
             sha(result / "gbs.log") == completion["gbs_log_sha256"] and
             sha(result / "k1.spec") == inventory["k1.spec"] and sha(rpm) == rpm_sha,
             "original build evidence changed during archiving")
        write(result / "VALIDATION.json", {"status": status, "mode": args.mode, "sdk_integrity": sdk_receipt,
                                            "buildconf_sha256": buildconf["sha256"], "buildconf_access": buildconf["method"],
                                            "rpm_sha256": rpm_sha, "gbs_completion": completion, **provenance, **checks})
        (result / "SHA256SUMS").write_text(sums(tree(result)))
        result.rename(final)
    return {"status": status, "mode": args.mode, "result": str(final)}


def compare_old_archive(work, filename, expected):
    saved = work / "publish" / filename
    if saved.exists() or saved.is_symlink():
        need(not saved.is_symlink() and sha(saved) == expected, f"legacy staged {filename} differs from original evidence")


def artifacts_sdk(work, sdk_path, expected):
    recorded = read(work / "INPUTS.json")["sdk"]
    need(HEADER.fullmatch(recorded["nevra"]), "invalid recorded SDK RPM identity")
    retained = work / "sdk-repo" / (recorded["nevra"] + ".rpm")
    need(not retained.is_symlink() and retained.resolve().is_relative_to(work.resolve()), "unsafe retained SDK RPM path")
    locked_sha = recorded["rpm_sha256"]
    need(expected is None or expected == locked_sha, "SDK SHA256 differs from original build")
    sdk = sdk_identity(retained, locked_sha)
    need(sdk == recorded, "retained SDK RPM header differs from original build")
    if sdk_path is not None:
        need(sha(sdk_path) == locked_sha, "SDK RPM SHA256 mismatch")
    return sdk


@contextmanager
def probe_lock(root):
    flags = os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(root / ".k1-probe.lock", flags, 0o600), "rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("this GBS probe root is already in use") from error
        yield


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    for option in ("kernel-src", "gbs-config", "sdk-rpm"):
        parser.add_argument("--" + option, type=Path)
    parser.add_argument("--build-root", type=Path, required=True)
    parser.add_argument("--sdk-sha256")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--sdk-host-sudo", action="store_true",
                        help="use sudo -n for read-only digest rechecks of deferred SDK files")
    parser.add_argument("--host-archive-sudo", action="store_true",
                        help="use sudo -n only if the retained worker buildconf is unreadable")
    parser.add_argument("--shared-lock", type=Path, action="append", default=[],
                        help="optional existing lock, repeat in the site's established acquisition order")
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--plan", action="store_true")
    operation.add_argument("--resume", action="store_true", help="validate an existing successful GBS RPM without building")
    operation.add_argument("--resume-artifacts-only", action="store_true",
                           help="validate retained GBS artifacts when Kernel Git identity cannot be reverified")
    args = parser.parse_args()
    resume = args.resume or args.resume_artifacts_only
    if args.resume_artifacts_only:
        if args.kernel_src is not None:
            parser.error("use --resume to verify an available Kernel worktree")
    elif not all((args.kernel_src, args.gbs_config, args.sdk_rpm, args.sdk_sha256)):
        parser.error("--kernel-src, --gbs-config, --sdk-rpm and --sdk-sha256 are required")
    need(os.geteuid() != 0, "run the probe as an ordinary user")
    if not resume:
        need(1 <= args.jobs <= (os.cpu_count() or 1) and args.timeout >= 30, "invalid jobs or timeout")
    verify_tree(PACKAGE, PACKAGE / "SHA256SUMS", omit={"SHA256SUMS"})
    source, cfg, sdk_file = (checked_path(path) if path is not None else None
                             for path in (args.kernel_src, args.gbs_config, args.sdk_rpm))
    config_digest = sha(cfg) if cfg else None
    root = checked_path(args.build_root, exists=False)
    need(root.parent.is_dir() and (source is None or not root.is_relative_to(source)) and not root.is_relative_to(PACKAGE),
         "use an independent GBS root under an existing directory")
    need(root.is_dir() and root.stat().st_uid == os.geteuid() if resume else not root.exists(),
         "resume requires an existing caller-owned GBS root; fresh builds require a new root")
    if not args.resume_artifacts_only:
        sdk = sdk_identity(sdk_file, args.sdk_sha256)
        identity = source_identity(source)
    if not resume:
        gbs_path = shutil.which("gbs")
        need(gbs_path, "GBS is not installed")
        gbs = checked_path(Path(gbs_path))
    if args.plan:
        with TemporaryDirectory(prefix="k1-probe-plan-", dir=root.parent) as temporary:
            receipt = build(args, Path(temporary), source, cfg, sdk_file, sdk, identity, gbs, plan=True)
    else:
        tools = ("rpm2cpio", "cpio") if resume else ("createrepo_c", "rpm2cpio", "cpio", "pgrep", "timeout")
        for tool in tools:
            need(shutil.which(tool), f"host dependency unavailable: {tool}")
        locks = [checked_path(path) for path in args.shared_lock]
        need(len(set(locks)) == len(locks) and all(path.is_file() for path in locks), "invalid shared lock files")
        with locks_in_order(locks):
            need(cfg is None or sha(cfg) == config_digest, "GBS config changed during preflight")
            if not resume:
                observation = resources([root.parent])
                root.mkdir(mode=0o700)
            with probe_lock(root):
                if resume:
                    state = read(root / "STATE.json")
                    need(state["mode"] == args.mode and state["status"] in ("FAILED", "STARTED") and
                         not (root / "result").exists(), "no unpublished probe of the requested mode to resume")
                    need(state["status"] != "STARTED" or (root / "k1-probe/GBS_COMPLETE.json").is_file(),
                         "the original build has not recorded a completed GBS run")
                else:
                    write(root / "RESOURCE_PREFLIGHT.json", observation)
                    write(root / "STATE.json", {"mode": args.mode, "status": "STARTED"})
                try:
                    if resume:
                        work = root / "k1-probe"
                        if args.resume_artifacts_only:
                            sdk = artifacts_sdk(work, sdk_file, args.sdk_sha256)
                            identity = None
                        config = ConfigParser(interpolation=None)
                        with (work / "gbs.conf").open() as stream:
                            config.read_file(stream)
                        profile = config["general"]["profile"].removeprefix("profile.")
                        need(re.fullmatch(r"[A-Za-z0-9_-]+", profile), "invalid retained GBS profile name")
                        receipt = finish(args, root, profile, cfg, sdk, identity)
                    else:
                        receipt = build(args, root, source, cfg, sdk_file, sdk, identity, gbs)
                except BaseException:
                    write(root / "STATE.json", {"mode": args.mode, "status": "FAILED"})
                    raise
                write(root / "STATE.json", {"mode": args.mode,
                                            "status": "PASS_ARTIFACT_CHECKS" if args.resume_artifacts_only else "PUBLISHED"})
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"K1 probe: {error}")
