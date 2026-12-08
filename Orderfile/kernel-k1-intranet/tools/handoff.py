"""Stage and execute a pinned Kernel K1 GBS task, or collect its evidence."""
import argparse
from configparser import ConfigParser
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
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
import tarfile
import tempfile

PACKAGE = Path(__file__).resolve().parents[1]
PINS = json.loads((PACKAGE / "pins/BASELINES.json").read_text())
MODES = ("A0", "matrix", "module", "temporal")
MODES_FOR_ARM = {"A0": "A0", "A1": "matrix", "AB": "matrix", "BA": "matrix"}
HEX = re.compile(r"[a-f0-9]{64}")
SAFE_PATH = re.compile(r"/[A-Za-z0-9_./+@-]+")
STRICT_COMMON = "STRICT_GIT_IDENTITY"
CONTENT_COMMON = "CONTENT_VERIFIED"
COMMON_MODES = (STRICT_COMMON, CONTENT_COMMON)
HISTORICAL = "HISTORICAL_REPRODUCTION"
FRESH = "FRESH_BASELINE"
BUILD_MODES = (HISTORICAL, FRESH)
RPM = re.compile(r"[a-zA-Z0-9_+.~-]+")
GUEST_FILES = {
    "kernel": ["guest/environment.sh", "guest/kernel.sh", "guest/record.py",
               "fixtures/VMLINUX_BCD_POC.patch", "fixtures/K-AB.order", "fixtures/K-BA.order"],
    "module": ["guest/environment.sh", "guest/module.sh", "fixtures/module-unique.patch",
               "fixtures/module-AB.order", "fixtures/module-BA.order",
               *("fixtures/module/" + name for name in ("Kbuild", "left.c", "right.c", "workload.h"))],
}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def run(args, **options):
    return subprocess.run([str(arg) for arg in args], check=True, **options)


def out(args, **options):
    return run(args, stdout=subprocess.PIPE, text=True, **options).stdout.strip()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else stream_sha(stream)


def stream_sha(stream):
    result = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        result.update(block)
    return result.hexdigest()


def read(path):
    return json.loads(path.read_text())


def put(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
        name = Path(temporary.name)
        try:
            json.dump(data, temporary, indent=2, sort_keys=True)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)


def tree(path, *, omit=()):
    root = path.resolve()
    entries = {}
    for item in sorted(path.rglob("*")):
        rel = item.relative_to(path).as_posix()
        need(not item.is_symlink() and item.resolve().is_relative_to(root), f"unexpected evidence symlink: {rel}")
        if item.is_dir() or rel in omit:
            continue
        need(item.is_file() and not re.search(r"[\r\n\\]", rel), f"unsupported evidence file: {rel}")
        entries[rel] = sha(item)
    return entries


def sums(data):
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(data.items()))


def verify_tree(base, manifest, *, omit=()):
    need(manifest.read_text() == sums(tree(base, omit=omit)), f"inventory mismatch: {manifest.name}")


def approved_path(base, string):
    path = (base / string).resolve(strict=True)
    need(SAFE_PATH.fullmatch(str(path)), f"path is not compatible with GBS/Kbuild: {path}")
    return path


def confirm_git(path, commit, files):
    need(out(["git", "-C", path, "rev-parse", "HEAD"]) == commit, "wrong locked checkout HEAD")
    for name, expected in files.items():
        need(sha(path / name) == expected, f"locked checkout content mismatch: {name}")


@dataclass(frozen=True)
class CommonDependency:
    checkout: Path
    mode: str
    source_root: Path
    sources: dict
    receipt: dict


def admit_common(checkout, mode=STRICT_COMMON):
    """Bind the original or published Common tree and capture the verified bytes."""
    need(mode in COMMON_MODES, f"unsupported Common dependency mode: {mode}")
    checkout = checkout.resolve(strict=True)
    git = ["git", "--no-replace-objects", "-C", checkout]
    need(Path(out([*git, "rev-parse", "--show-toplevel"])).resolve() == checkout,
         "Common checkout must be the Git worktree root")
    original = PINS["common_commit"]
    delivery = PINS["common_delivery"]
    strict = mode == STRICT_COMMON
    commit = original if strict else delivery["commit"]
    need(out([*git, "rev-parse", "HEAD"]) == commit, f"wrong Common checkout HEAD for {mode}")
    prefix = "" if strict else delivery["directory"] + "/"
    source_root = checkout / prefix
    sources = {}
    for name, expected in PINS["common_files"].items():
        source = source_root / name
        need(source.is_file() and source.resolve() == source,
             f"missing or symlinked Common dependency: {name}")
        data = source.read_bytes()
        committed = run([*git, "show", f"{commit}:{prefix}{name}"], stdout=subprocess.PIPE).stdout
        need(data == committed and hashlib.sha256(data).hexdigest() == expected,
             f"locked Common content mismatch: {name}")
        sources[name] = data
    return CommonDependency(checkout, mode, source_root, sources, {
        "mode": mode,
        "source_commit_record": original,
        "verified_checkout_commit": commit,
        "original_git_identity_verified": strict,
        "files_sha256": PINS["common_files"],
    })


def require_common_receipt(inputs, dependency):
    if "common_dependency" not in inputs:
        # Existing v1 receipts were produced with the strict original checkout.
        need(dependency.mode == STRICT_COMMON and
             "common_delivery" not in inputs["pinned_baselines"] and
             inputs["pinned_baselines"]["common_commit"] == PINS["common_commit"] and
             inputs["pinned_baselines"]["common_files"] == PINS["common_files"],
             "legacy result requires the original strict Common checkout")
    else:
        need(inputs["common_dependency"] == dependency.receipt, "result Common dependency differs")


def descriptor(path):
    return {"path": str(path), "sha256": sha(path)}


def locked_file(base, entry, name):
    path = approved_path(base, entry["path"])
    need(path.is_file() and HEX.fullmatch(entry["sha256"]) and sha(path) == entry["sha256"],
         f"input digest mismatch: {name}")
    return path


def build_mode(config):
    mode = config.get("build_mode", HISTORICAL)
    need(mode in BUILD_MODES, f"unsupported build mode: {mode}")
    return mode


def confirm_kernel_commit(checkout):
    commit = PINS["kernel_commit"]
    git = ["git", "--no-replace-objects", "-C", checkout]
    need(out([*git, "rev-parse", "--verify", f"{commit}^{{commit}}"]) == commit,
         "missing pinned kernel source commit")
    for name, digest in PINS["kernel_source_files"].items():
        blob = run([*git, "show", f"{commit}:{name}"], stdout=subprocess.PIPE).stdout
        need(hashlib.sha256(blob).hexdigest() == digest, f"pinned kernel source differs: {name}")


LOCKED_KEYS = ("gbs", "gbs_config", "buildconf", "dependency_inventory", "source_rpm",
               "published_config", "sdk_rpm")


def fresh_inputs(base, raw):
    need("fresh_lock" in raw, "FRESH_BASELINE needs prepare-fresh.sh to finish first")
    seal = read(locked_file(base, raw["fresh_lock"], "fresh_lock"))
    need(seal.get("status") == "SEALED" and seal.get("kernel_commit") == PINS["kernel_commit"],
         "wrong fresh kernel preparation receipt")
    need({key: raw[key] for key in LOCKED_KEYS} == seal["inputs"] and
         raw["guest_locks"] == seal["guest_locks"] and
         raw["offline_repo"] == seal["offline_repo"] and raw["guest_llvm"] == seal["guest_llvm"] and
         raw["guest_sdk"] == seal["guest_sdk"], "fresh build configuration differs from the sealed inputs")
    return seal



def settings(config):
    config = config.resolve(strict=True)
    raw = read(config)
    base = config.parent
    mode = build_mode(raw)
    locked = {}
    if mode == FRESH:
        locked["fresh_inputs"] = fresh_inputs(base, raw)
    locked.update({key: locked_file(base, raw[key], key) for key in LOCKED_KEYS})
    if mode == HISTORICAL:
        for name, key in (("source_rpm", "kernel_srpm_sha256"), ("published_config", "published_config_sha256"),
                          ("sdk_rpm", "kernel_sdk_rpm_sha256")):
            need(raw[name]["sha256"] == PINS[key], f"input does not match published baseline: {name}")
    for key in ("kernel_checkout", "common_checkout", "offline_repo", "gbs_root_parent", "output"):
        locked[key] = approved_path(base, raw[key])
        need(locked[key].is_dir(), f"directory required: {key}")
    if mode == FRESH:
        confirm_kernel_commit(locked["kernel_checkout"])
    else:
        confirm_git(locked["kernel_checkout"], PINS["kernel_commit"], PINS["kernel_source_files"])
    locked["common_dependency"] = admit_common(locked["common_checkout"],
                                                raw.get("common_dependency_mode", STRICT_COMMON))
    need((locked["offline_repo"] / "repodata/repomd.xml").is_file(), "missing offline repository metadata")
    need(locked["sdk_rpm"].is_relative_to(locked["offline_repo"]), "SDK RPM must be in locked repository")
    locks = [approved_path(base, value) for value in raw["locks_in_order"]]
    need(len(locks) == 2 and not locks[0].samefile(locks[1]) and all(p.is_file() for p in locks),
         "two distinct pre-provisioned shared lock files required")
    llvm, sdk = raw["guest_llvm"], raw["guest_sdk"]
    need(llvm == "1" or (SAFE_PATH.fullmatch(llvm) and llvm.endswith("/")), "invalid Kbuild LLVM prefix")
    need(SAFE_PATH.fullmatch(sdk), "SDK directory must be an absolute guest path")
    need(type(raw["jobs"]) is int and 1 <= raw["jobs"] <= (os.cpu_count() or 1), "invalid Kbuild jobs")
    need(type(raw["gbs_timeout_seconds"]) is int and raw["gbs_timeout_seconds"] > 30, "invalid GBS budget")
    locked["locks"] = locks
    for mode in ("kernel", "module"):
        item = raw["guest_locks"][mode]
        path = approved_path(base, item["path"])
        need(sha(path) == item["sha256"], f"guest lock digest mismatch: {mode}")
        lock = read(path)
        tools = lock["tools"]
        need(set(tools) == {"clang", "ld.lld", "llvm-ar", "llvm-readelf"} and
             all(HEX.fullmatch(value) for value in tools.values()), "incomplete guest tool lock")
        rows = lock["installed_rpms"]
        need(rows and len(set(rows)) == len(rows) and all(RPM.fullmatch(row) for row in rows),
             "incomplete or malformed guest RPM closure")
        locked[mode + "_lock"] = path
    return raw, locked


@contextmanager
def locks_in_order(paths):
    with ExitStack() as stack:
        for path in paths:
            handle = stack.enter_context(path.open("rb"))
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError("shared build lock busy; no build was started") from error
        yield


def resources(paths, mode):
    jobs = subprocess.run(["pgrep", "-x", "gbs"], capture_output=True, text=True, check=False)
    need(jobs.returncode == 1, "active GBS process detected or inventory unavailable")
    disk = {str(path): round(shutil.disk_usage(path).free / 2**30, 2) for path in paths}
    memory = int(re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)[1])
    pressure = float(re.search(r"^full .*?avg60=(\S+)", Path("/proc/pressure/io").read_text(), re.M)[1])
    minimum = 80 if mode in ("A0", "matrix", "all") else 50
    # The build and the retained private artifact tree can live on different filesystems.
    need(min(disk.values()) >= minimum and memory >= 10 * 1024**2 and pressure <= 20,
         f"resource preflight failed: free GiB={disk}, memory KiB={memory}, I/O full avg60={pressure}")
    return {"free_gib": disk, "mem_available_kib": memory, "io_full_avg60": pressure}


def window(raw):
    starts = datetime.fromisoformat(raw["window_utc"]["start"].replace("Z", "+00:00"))
    ends = datetime.fromisoformat(raw["window_utc"]["end"].replace("Z", "+00:00"))
    need(starts.utcoffset() == ends.utcoffset() == timezone.utc.utcoffset(None), "window must use UTC")
    now = datetime.now(timezone.utc)
    seconds = int((ends - now).total_seconds())
    need(starts <= now < ends and seconds > 30, "no approved execution window available")
    return seconds


def gbs_help(path):
    version = out([path, "--version"])
    help_text = out([path, "build", "--help"])
    need(all(flag in help_text for flag in ("--profile", "--buildroot", "--include-all", "--style", "--threads",
                                          "--disable-debuginfo", "--skip-conf-repos", "--define",
                                          "--repository", "--dist")), "installed GBS CLI differs from the known dialect")
    return version


def dist_name(profile):
    name = profile.replace("-", "_")
    return "tizen" + name if name[0].isdigit() else name



def config_profile(path, work):
    config = ConfigParser(interpolation=None)
    config.read(path)
    profile = config["general"]["profile"].removeprefix("profile.")
    need(re.fullmatch(r"[A-Za-z0-9_-]+", profile), "invalid GBS profile name")
    # Match the observed GBS config, but never write to a legacy worker or scratch directory.
    for section in config.sections():
        for key, directory in (("tmpdir", "tmp"), ("buildroot", "unused")):
            if key in config[section] or section == "general":
                config.set(section, key, str(work / directory))
    (work / "tmp").mkdir()
    replacement = work / "gbs.conf"
    with replacement.open("w") as stream:
        config.write(stream)
    return replacement, profile


def rpm_extract(rpm, directory):
    directory.mkdir()
    # Admit only regular files/directories inside the verified RPM; no device nodes/symlinks.
    listing = out(["rpm", "-qp", "--qf", "[%{FILENAMES}\t%{FILEMODES:perms}\n]", rpm]).splitlines()
    for line in listing:
        name, mode = line.split("\t")
        safe = Path(name.removeprefix("/"))
        need(".." not in safe.parts and safe.parts and mode.startswith(("-", "d")), "unsafe RPM payload")
    with subprocess.Popen(["rpm2cpio", str(rpm)], stdout=subprocess.PIPE) as source:
        try:
            run(["cpio", "-idm", "--quiet", "--no-absolute-filenames"], cwd=directory, stdin=source.stdout)
        finally:
            source.stdout.close()
        need(source.wait() == 0, "rpm2cpio failed")


def kernel_spec(source_spec, fresh=None):
    digest = PINS["published_spec_sha256"] if fresh is None else fresh["srpm_payload"]["linux-rpi.spec"]
    need(sha(source_spec) == digest, "locked spec digest differs")
    text = source_spec.read_text()
    deps = re.findall(r"^BuildRequires: .*$", text, re.M)
    sources = re.findall(r"^(?:Source\d+|Patch\d+): .*$", text, re.M)
    prep = text.partition("\n%prep\n")[2].partition("\n%build\n")[0]
    if fresh is None:
        need(f"platform/kernel/linux-rpi#{PINS['kernel_commit']}" in text, "published spec source identity differs")
        need(len(sources) == 11 and re.findall(r"^%patch(\d+) -p1$", prep, re.M) == list("012345678"),
             "published patch series differs")
    else:
        need([line.split(":", 1)[0] for line in sources] == ["Source0", "Source1001"] and
             not re.search(r"(?m)^%(patch|autopatch)", prep), "unexpected fresh source or patch series")
    need(len(deps) == 14 and prep.count("%setup -q") == 1, "locked kernel spec structure differs")
    prep = prep.replace("%setup -q", "%setup -q -n rpi4-linux-kernel-6.12.80")
    return deps, sources, prep


MODULE_DEPS = ["BuildRequires: arm-rpi4-linux-kernel-devel = 6.12.80-0", "BuildRequires: python3",
               "BuildRequires: bc", "BuildRequires: bison", "BuildRequires: flex",
               "BuildRequires: elfutils", "BuildRequires: dwarves"]


def spec_text(mode, private, payload, raw, *, fresh=None, census=False):
    kernel = mode in ("A0", "matrix")
    name = "orderfile-k1-" + mode.lower()
    if kernel:
        deps, sources, prep = kernel_spec(private, fresh)
    else:
        deps, sources, prep = MODULE_DEPS, [], "%setup -q -c -T\n"
    if census:
        sources, prep = [], "%setup -q -c -T\n"
    prep += '\nmkdir -p k1-input\nchmod 700 k1-input\n'
    for number, filename in enumerate(sorted(payload), 100):
        sources.append(f"Source{number}: {filename}")
        prep += f'cp "%{{SOURCE{number}}}" "k1-input/{filename}"\n'
    entry = "kernel.sh" if kernel else "module.sh"
    build = (f'bash "$PWD/k1-input/{entry}" "$PWD/k1-input" {mode} {raw["jobs"]} '
             f'{raw["guest_llvm"]} {raw["guest_sdk"]}')
    if census:
        build = (f"""bash -c 'source "$1/environment.sh" "$2"; observe_tools "$3"' """
                 f'_ "$PWD/k1-input" {raw["guest_llvm"]} "$PWD/evidence/tools"')
    return f"""Name: {name}
Version: 6.12.80
Release: 0
Summary: Isolated Kernel K1 research evidence
License: GPL-2.0-only
ExclusiveArch: armv7l
{chr(10).join(deps)}
{chr(10).join(sources)}
%description
K1 research artifacts under an isolated evidence path.

%prep
{prep}
%build
{build}

%install
mkdir -p "%{{buildroot}}/usr/share/{name}"
tar -cf "%{{buildroot}}/usr/share/{name}/evidence.tar" -C evidence .

%files
/usr/share/{name}/evidence.tar
"""


def stage(lane, mode, raw, paths):
    staging = lane / "source"
    packaging = staging / "packaging"
    packaging.mkdir(parents=True)
    kernel = mode in ("A0", "matrix")
    kind = "kernel" if kernel else "module"
    private = None
    if kernel:
        extracted = lane / "srpm"
        rpm_extract(paths["source_rpm"], extracted)
        if "fresh_inputs" in paths:
            need(tree(extracted) == paths["fresh_inputs"]["srpm_payload"], "sealed fresh SRPM payload differs")
        else:
            verify_tree(extracted, PACKAGE / "pins/SRPM_PAYLOAD.sha256")
        private = extracted / "linux-rpi.spec"
        for item in extracted.iterdir():
            need(item.is_file(), "unexpected SRPM path")
            if item != private:
                (packaging / item.name).hardlink_to(item)
    payload = []
    for rel in GUEST_FILES[kind]:
        item = PACKAGE / rel
        shutil.copyfile(item, packaging / item.name)
        payload.append(item.name)
    shutil.copyfile(paths[kind + "_lock"], packaging / "guest-lock.json")
    payload.append("guest-lock.json")
    if kernel:
        shutil.copyfile(paths["published_config"], packaging / "published.config")
        (packaging / "published-source.sha256").write_text(sums(PINS["kernel_source_files"]))
        payload.extend(["published.config", "published-source.sha256"])
    spec = packaging / "k1.spec"
    spec.write_text(spec_text(mode, private, payload, raw, fresh=paths.get("fresh_inputs")))
    definitions = ["--define", "_toolchain_override clang", "--define", f"_smp_mflags -j{raw['jobs']}"]
    nvr = out(["rpmspec", "--target", "armv7l", *definitions, "-q", "--srpm", "--qf",
               "%{NAME}-%{VERSION}-%{RELEASE}", spec])
    need(RPM.fullmatch(nvr), "unexpected spec NVR")
    run(["git", "init", "-q", staging])
    run(["git", "-C", staging, "add", "-f", "packaging"])
    run(["git", "-C", staging, "-c", "user.name=K1 Research", "-c", "user.email=k1@localhost",
         "commit", "-qm", "Pin isolated K1 build inputs"])
    return staging, nvr, definitions


def argv_for(paths, actual, profile, root, definitions):
    return list(map(str, [paths["gbs"], "-c", actual, "build", "-P", profile, "-A", "armv7l", "-B", root,
        "--include-all", "--style", "tar", "--threads", "1", "--disable-debuginfo", *definitions,
        "--skip-conf-repos", "-R", paths["offline_repo"], "-D", paths["buildconf"]]))


def untar(source, directory):
    directory.mkdir()
    with tarfile.open(source) as archive:
        entries = set()
        for member in archive.getmembers():
            entry = Path(member.name)
            need(not entry.is_absolute() and ".." not in entry.parts and entry not in entries and
                 (member.isdir() or member.isfile()), "unsafe or duplicate nested tar entry")
            entries.add(entry)
        # Names, types, uniqueness and the fresh extraction directory are checked above.
        archive.extractall(directory)


def worker(command, staging, lane, budget, approved_until):
    # Do not release the shared locks while any receiver-side GBS process is still draining.
    allowed = min(budget, approved_until - 15)
    need(allowed > 15, "insufficient approved window remains after staging")
    with (lane / "gbs.log").open("w") as log:
        proc = subprocess.Popen(["timeout", "--kill-after=10", str(allowed), *command],
                                cwd=staging, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            status = proc.wait()
        except BaseException:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait()
            raise
        need(status == 0, f"GBS failed with exit {status}; private evidence is in {lane}")


def process_build(mode, session, raw, paths, version):
    final = paths["output"] / (session + "-" + mode)
    need(not final.exists(), "result already exists; use validate or a new session")
    lane = paths["output"] / (session + "-" + mode + ".attempt")
    lane.mkdir(mode=0o700)
    root = paths["gbs_root_parent"] / (session + "-" + mode)
    put(lane / "STATE.json", {"status": "STARTED", "mode": mode})
    try:
        root.mkdir(mode=0o700)
        staging, nvr, flags = stage(lane, mode, raw, paths)
        actual, profile = config_profile(paths["gbs_config"], lane)
        source = root / "local/sources" / dist_name(profile) / nvr
        shutil.copytree(staging / "packaging", source)
        command = argv_for(paths, actual, profile, root, flags)
        put(lane / "GBS_ARGV.json", command)
        locked_names = LOCKED_KEYS
        put(lane / "INPUTS.json", {"gbs_version": version, "immutable_inputs": {
                 key: raw[key]["sha256"] for key in locked_names},
                 "build_mode": build_mode(raw),
                 "fresh_lock_sha256": raw.get("fresh_lock", {}).get("sha256"),
                 "approval_window_utc": raw["window_utc"], "guest_locks": {key: value["sha256"]
                     for key, value in raw["guest_locks"].items()}, "gbscfg_effective_sha256": sha(actual),
                 "package_files": tree(source), "handoff_sha256": sha(PACKAGE / "SHA256SUMS"),
                 "pinned_baselines": PINS, "common_dependency": paths["common_dependency"].receipt,
                 "build_root": str(root), "profile": profile})
        observation = resources([paths["output"], paths["gbs_root_parent"]], mode)
        put(lane / "RESOURCE_PREFLIGHT.json", observation)
        worker(command, staging, lane, raw["gbs_timeout_seconds"], window(raw))
        rpms = root / "local/repos" / dist_name(profile) / "armv7l/RPMS"
        candidates = [path for path in sorted(rpms.glob("*.armv7l.rpm"))
                      if out(["rpm", "-qp", "--qf", "%{NAME}", path]) == "orderfile-k1-" + mode.lower()]
        need(len(candidates) == 1, "expected exactly one K1 evidence RPM")
        rpm = candidates[0]
        need(out(["rpm", "-qp", "--qf", "%{ARCH}", rpm]) == "armv7l", "unexpected RPM architecture")
        shutil.copyfile(rpm, lane / rpm.name)
        extracted = lane / "rpm-payload"
        rpm_extract(rpm, extracted)
        nested = extracted / "usr/share" / ("orderfile-k1-" + mode.lower()) / "evidence.tar"
        untar(nested, lane / "evidence")
        from validate import validate
        shutil.copyfile(staging / "packaging/k1.spec", lane / "k1.spec")
        put(lane / "VALIDATION.json", validate(mode, lane / "evidence", paths["common_dependency"]))
        result = lane / "publish"
        result.mkdir()
        for item in (lane / "evidence", lane / "GBS_ARGV.json", lane / "INPUTS.json",
                     lane / "RESOURCE_PREFLIGHT.json", lane / "gbs.log", lane / "k1.spec", lane / "VALIDATION.json", lane / rpm.name):
            item.rename(result / item.name)
        put(result / "STATE.json", {"status": "PASS", "mode": mode})
        (result / "SHA256SUMS").write_text(sums(tree(result)))
        result.rename(final)
        put(lane / "STATE.json", {"status": "PUBLISHED", "mode": mode})
    except BaseException as error:
        put(lane / "STATE.json", {"status": "FAILED", "mode": mode, "error": str(error)})
        raise
    return final


def public_result(mode, evidence):
    if mode in ("module", "temporal"):
        if mode == "module":
            need(evidence.get("same_binary") is True, "incomplete module summary")
            return {"scope": "MODULE_LD_R", "same_binary": True, "runtime_validation": "NOT_EXECUTED", "arms": 3}
        need(evidence.get("runtime") == "NOT_LINKED" and evidence.get("profraw") == "NOT_COLLECTED",
             "invalid Temporal summary")
        return {"scope": "KERNEL_TEMPORAL_COMPILE_ABI", "runtime": "NOT_LINKED", "profraw": "NOT_COLLECTED"}
    names = ("A0",) if mode == "A0" else ("A1", "AB", "BA")
    need(set(evidence["arms"]) == set(names), "invalid kernel summary arms")
    rows = {}
    for name in names:
        arm = evidence["arms"][name]
        need(set(arm["order"]) == {"_bcd2bin", "_bin2bcd"} and len(arm["order"]) == 2, "unexpected symbol")
        scalar = {key: arm[key] for key in ("ehabi_count", "thunk_count", "thunk_symbol_bytes")}
        lengths = {key: arm["bytes"][key] for key in ("vmlinux", "Image", "zImage")}
        need(all(type(value) is int and value >= 0 for value in [*scalar.values(), *lengths.values()]),
             "invalid numeric validation evidence")
        rows[name] = {"order": arm["order"], "bytes": lengths, **scalar}
    return {"scope": "KERNEL_STATIC", "closure_identical": mode == "matrix", "arms": rows}


def collect(output, session, destination):
    need(not destination.exists() and not destination.is_symlink(), "collection output already exists")
    with tempfile.TemporaryDirectory(prefix=".k1-collect-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "result"
        staging.mkdir(mode=0o700)
        archive_results(output, session, staging)
        need(not destination.exists(), "collection destination changed while archiving")
        staging.rename(destination)


def archive_results(output, session, destination):
    private = destination / "KERNEL_K1_INTERNAL_EVIDENCE.tar"
    summary = {"scope": "STATIC_AND_COMPILE_ONLY", "lanes": {}}
    with tarfile.open(private, "w") as archive:
        for mode in MODES:
            lane = output / (session + "-" + mode)
            attempt = output / (session + "-" + mode + ".attempt")
            if lane.is_dir():
                verify_tree(lane, lane / "SHA256SUMS", omit={"SHA256SUMS"})
                archive.add(lane, arcname=mode)
                result = read(lane / "VALIDATION.json")
                summary["lanes"][mode] = {"status": "PASS", "evidence_inventory_sha256": sha(lane / "SHA256SUMS"),
                                           **public_result(mode, result["public"])}
            else:
                summary["lanes"][mode] = {"status": "FAILED" if attempt.is_dir() else "NOT_EXECUTED"}
                if attempt.is_dir():
                    for name in ("STATE.json", "INPUTS.json", "GBS_ARGV.json", "gbs.log", "RESOURCE_PREFLIGHT.json",
                                 "VALIDATION.json", "evidence"):
                        path = attempt / name
                        if path.exists():
                            need(not path.is_symlink(), "unexpected private evidence symlink")
                            if path.is_dir():
                                tree(path)
                            archive.add(path, arcname=mode + "-failed/" + name)
    put(destination / "KERNEL_K1_REDACTED_SUMMARY.json", summary)
    (destination / "SHA256SUMS").write_text(sums(tree(destination)))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("entry", choices=("preflight", "build-kernel", "build-module", "build-temporal-probe",
                                          "validate", "collect-results"))
    parser.add_argument("arm", choices=MODES_FOR_ARM, nargs="?")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--session", default="k1")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--destination", type=Path)
    args = parser.parse_args()
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", args.session), "invalid run name")
    need((args.entry == "build-kernel") == bool(args.arm), "only build-kernel requires an arm argument")
    need(not args.plan or args.entry.startswith("build-"), "--plan is a build-entry option")
    verify_tree(PACKAGE, PACKAGE / "SHA256SUMS", omit={"SHA256SUMS"})
    if args.entry == "collect-results":
        need(args.destination is not None, "provide --destination")
        output = approved_path(args.config.resolve().parent, read(args.config)["output"])
        collect(output, args.session, args.destination.resolve())
        print(args.destination.resolve())
        return
    if args.entry == "validate":
        raw = read(args.config)
        base = args.config.resolve().parent
        output = approved_path(base, raw["output"])
        common = admit_common(approved_path(base, raw["common_checkout"]),
                              raw.get("common_dependency_mode", STRICT_COMMON))
        from validate import validate
        found = False
        reference = None
        for mode in MODES:
            lane = output / (args.session + "-" + mode)
            if lane.is_dir():
                verify_tree(lane, lane / "SHA256SUMS", omit={"SHA256SUMS"})
                identity = read(lane / "INPUTS.json")
                require_common_receipt(identity, common)
                baseline = {key: identity[key] for key in ("gbs_version", "immutable_inputs", "guest_locks",
                                                            "handoff_sha256", "pinned_baselines")}
                baseline.update(build_mode=identity.get("build_mode", HISTORICAL),
                                fresh_lock_sha256=identity.get("fresh_lock_sha256"))
                need(reference is None or baseline == reference, "the lanes of this session used different inputs")
                reference = baseline
                print(json.dumps(validate(mode, lane / "evidence", common)["public"], sort_keys=True))
                found = True
        need(found, "no final artifacts for this session")
        return
    raw, paths = settings(args.config)
    mode = (MODES_FOR_ARM[args.arm] if args.arm else
            {"build-module": "module", "build-temporal-probe": "temporal", "preflight": "all"}[args.entry])
    for tool in ("git", "rpm", "rpm2cpio", "rpmspec", "cpio", "pgrep", "timeout"):
        need(shutil.which(tool), f"host dependency missing: {tool}")
    if args.plan:
        with tempfile.TemporaryDirectory(prefix=".k1-plan-", dir=paths["output"]) as temporary:
            sandbox = Path(temporary)
            _, _, flags = stage(sandbox, mode, raw, paths)
            actual, profile = config_profile(paths["gbs_config"], sandbox)
            command = argv_for(paths, actual, profile, paths["gbs_root_parent"] / (args.session + "-" + mode), flags)
            print(json.dumps({"status": "PLAN_ONLY", "mode": mode, "argv": command}, indent=2))
        return
    with locks_in_order(paths["locks"]):
        version = gbs_help(paths["gbs"])
        observation = resources([paths["output"], paths["gbs_root_parent"]], mode)
        window(raw)
        verify_tree(paths["offline_repo"], paths["dependency_inventory"])
        lane = paths["output"] / (args.session + "-" + mode)
        if mode == "matrix" and lane.is_dir():
            verify_tree(lane, lane / "SHA256SUMS", omit={"SHA256SUMS"})
            inputs = read(lane / "INPUTS.json")
            require_common_receipt(inputs, paths["common_dependency"])
            need(inputs["handoff_sha256"] == sha(PACKAGE / "SHA256SUMS"),
                 "existing matrix used a different handoff")
            from validate import validate
            validate(mode, lane / "evidence", paths["common_dependency"])
            print(lane / "evidence" / args.arm)
        elif mode == "all":
            print(json.dumps({"status": "PASS_SNAPSHOT_ONLY", "gbs_version": version,
                              "resources": observation,
                              "common_dependency": paths["common_dependency"].receipt}, indent=2))
        else:
            result = process_build(mode, args.session, raw, paths, version)
            print(result / "evidence" / args.arm if args.arm else result)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"K1: {error}")
