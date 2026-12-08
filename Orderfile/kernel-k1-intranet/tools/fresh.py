"""Prepare native GBS inputs and seal the per-role dependencies before K1 trials."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from handoff import (FRESH, LOCKED_KEYS, PACKAGE, PINS, RPM, SAFE_PATH, STRICT_COMMON,
                     admit_common, approved_path, argv_for, build_mode, confirm_kernel_commit, config_profile,
                     descriptor, dist_name, gbs_help, locks_in_order, need, out, put, read, resources, rpm_extract,
                     run, sha, spec_text, sums, tree, untar, verify_tree, window, worker)

NATIVE = "rpi4-linux-kernel"
SDK = "arm-rpi4-linux-kernel-devel"
VERSION = "6.12.80"
TARGET = "armv7l"
SOURCE_NAME = f"linux-kernel-{VERSION}.tar.xz"
RPM_QUERY = "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}"
SDK_CFG = "*/kernel-devel-arm-rpi4/.config"
PROBE_TOOLS = ("clang", "ld.lld", "llvm-ar", "llvm-readelf")



def receiver_path(base, value):
    return approved_path(base, Path(value).expanduser())


def package_id(rpm):
    return out(["rpm", "-qp", "--qf", RPM_QUERY, rpm])


def pick_package(folder, expected):
    name = folder / (expected + ".rpm")
    if name.is_file():
        if expected.endswith(".src"):
            tag = out(["rpm", "-qp", "--qf", "%{NAME}-%{VERSION}-%{RELEASE} %{SOURCEPACKAGE}", name])
            need(tag == expected.removesuffix(".src") + " 1", "GBS source RPM header differs")
        else:
            need(package_id(name) == expected, "GBS binary RPM header differs")
    else:
        raise ValueError(f"GBS did not produce {expected}.rpm")
    return name


def extract_config(rpm, target):
    with subprocess.Popen(["rpm2cpio", str(rpm)], stdout=subprocess.PIPE) as source, target.open("wb") as output:
        try:
            run(["cpio", "--extract", "--to-stdout", "--quiet", SDK_CFG], stdin=source.stdout, stdout=output)
        finally:
            source.stdout.close()
        need(source.wait() == 0 and output.tell() > 0, "failed to extract SDK .config")


def config_values(path):
    options = {}
    for line in path.read_text().splitlines():
        match = re.fullmatch(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set", line)
        if match:
            options[match[1] or match[3]] = match[2] if match[1] else "n"
    need(options, "empty SDK kernel config")
    return options


def require_same_config(reference, actual):
    first, second = config_values(reference), config_values(actual)
    version_fields = {"CONFIG_CC_VERSION_TEXT", "CONFIG_CC_VERSION", "CONFIG_CLANG_VERSION",
                      "CONFIG_LD_VERSION", "CONFIG_LLD_VERSION", "CONFIG_AS_VERSION"}
    changed = sorted(key for key in first.keys() | second.keys() if key not in version_fields
                     and first.get(key, "n") != second.get(key, "n"))
    need(not changed, "native SDK configuration differs from the published reference: " + ", ".join(changed))
    for key, value in {"CONFIG_ARM": "y", "CONFIG_CC_IS_CLANG": "y", "CONFIG_LD_IS_LLD": "y",
                       "CONFIG_CLANG_VERSION": "220108", "CONFIG_LLD_VERSION": "220108",
                       "CONFIG_LTO_CLANG": "n", "CONFIG_LD_DEAD_CODE_DATA_ELIMINATION": "n"}.items():
        need(second.get(key, "n") == value, f"unexpected native SDK config: {key}")


def prepare_native_source(kernel, staging):
    packaging = staging / "packaging"
    packaging.mkdir(parents=True)
    commit = PINS["kernel_commit"]
    for name in ("linux-rpi.spec", "linux-rpi.manifest", "baselibs.conf"):
        data = run(["git", "--no-replace-objects", "-C", kernel, "show", f"{commit}:packaging/{name}"],
                   stdout=subprocess.PIPE).stdout
        (packaging / name).write_bytes(data)
    with subprocess.Popen(["git", "--no-replace-objects", "-C", str(kernel), "archive", "--format=tar",
                           f"--prefix={NATIVE}-{VERSION}/", commit], stdout=subprocess.PIPE) as source, \
            (packaging / SOURCE_NAME).open("wb") as output:
        try:
            run(["xz", "-T1", "-1"], stdin=source.stdout, stdout=output)
        finally:
            source.stdout.close()
        need(source.wait() == 0, "pinned kernel source export failed")
    return packaging


def init_package(staging):
    run(["git", "init", "--quiet", staging])
    run(["git", "-C", staging, "add", "-f", "packaging"])
    run(["git", "-C", staging, "-c", "user.name=K1 Research", "-c", "user.email=k1@localhost",
         "-c", "commit.gpgsign=false", "commit", "-qm", "Stage K1 GBS source"])


def run_gbs(lane, root, staging, gbs_cfg, raw, paths, package, *, offline, debuginfo=False):
    actual, profile = config_profile(gbs_cfg, lane)
    dist = dist_name(profile)
    root.mkdir(mode=0o700)
    init_package(staging)
    shutil.copytree(staging / "packaging", root / "local/sources" / dist / f"{package}-{VERSION}-0")
    definitions = ["--define", "_toolchain_override clang", "--define", f"_smp_mflags -j{raw['jobs']}"]
    if offline:
        command = argv_for(paths, actual, profile, root, definitions)
        if debuginfo:
            command.remove("--disable-debuginfo")
    else:
        command = list(map(str, [paths["gbs"], "-c", actual, "build", "-P", profile, "-A", TARGET,
                                  "-B", root, "--include-all", "--style", "tar", "--threads", "1", *definitions]))
    put(lane / "GBS_ARGV.json", command)
    worker(command, staging, lane, raw["gbs_timeout_seconds"], window(raw))
    return root / "local/repos" / dist / TARGET, dist


def distconf_from_worker(root, lane, dist):
    guest = root / "local/BUILD-ROOTS" / f"scratch.{TARGET}.0"
    need(guest.is_dir() and not guest.is_symlink(), "isolated GBS scratch worker evidence unavailable")
    buildconf = guest / f"{dist}.conf"
    need(buildconf.is_file(), "GBS did not retain its effective buildconf")
    shutil.copyfile(buildconf, lane / "build.conf")
    return guest


def native_evidence(root, lane, dist, llvm, expected):
    guest = distconf_from_worker(root, lane, dist)
    script = (PACKAGE / "guest/environment.sh").read_text() + """
observe_tools "$1"
cat "$1/installed-rpms.txt" "$1/tools.sha256"
"""
    evidence = out(["sudo", "-n", shutil.which("chroot"), guest, "/bin/bash", "-c", script,
                    "k1-native-observation", llvm, "/tmp/k1-native-input-receipt"])
    (lane / "native-guest.txt").write_text(evidence + "\n")
    names = [row for row in evidence.splitlines() if RPM.fullmatch(row)]
    hashes = [row.split()[0] for row in evidence.splitlines() if re.match(r"^[a-f0-9]{64}  ", row)]
    need(sorted(names) == expected["installed_rpms"] and
         hashes == [expected["tools"][key] for key in PROBE_TOOLS],
         "native GBS guest differs from the initial dependency and toolchain census")


def snapshot_rpms(search, wanted, sdk, destination):
    destination.mkdir()
    sdk_id = package_id(sdk) if sdk is not None else None
    seen = {}
    for root in search:
        for rpm in sorted(root.rglob("*.rpm")):
            if not rpm.is_file() or rpm.name.endswith(".src.rpm"):
                continue
            # Some caches rename the RPMs. Use RPM headers rather than basenames.
            key = package_id(rpm)
            if key not in wanted or key == sdk_id:
                continue
            digest = sha(rpm)
            need(key not in seen or seen[key][0] == digest, f"ambiguous cached RPM bytes for {key}")
            seen.setdefault(key, (digest, rpm))
    missing = sorted(wanted - seen.keys() - {sdk_id})
    need(not missing, "active GBS cache lacks installed RPM bytes: " + ", ".join(missing))
    if sdk is not None:
        seen[sdk_id] = (sha(sdk), sdk)
    for key, (digest, source) in sorted(seen.items()):
        need(RPM.fullmatch(key), "invalid cached RPM identity")
        target = destination / (key + ".rpm")
        shutil.copyfile(source, target)
        need(sha(target) == digest, f"RPM bytes changed when snapshotting {key}")
    run(["createrepo_c", "--quiet", destination])


def observed_lock(tools, offline):
    paths = (tools / "tools.sha256").read_text().splitlines()
    names = (tools / "installed-rpms.txt").read_text().splitlines()
    need(len(paths) == len(PROBE_TOOLS) and names and len(set(names)) == len(names) and
         all(RPM.fullmatch(name) for name in names), "incomplete guest census")
    hashes = dict(zip(PROBE_TOOLS, (line.split()[0] for line in paths)))
    need(all(re.fullmatch("[a-f0-9]{64}", digest) for digest in hashes.values()), "invalid guest tool digests")
    need(offline is None or all((offline / (name + ".rpm")).is_file() or
                                name.startswith("gpg-pubkey-") for name in names),
         "guest census resolved RPMs outside the sealed repository")
    return {"tools": hashes, "installed_rpms": sorted(names)}


def census(mode, lane, root, gbs_cfg, raw, paths, source_spec, seal, *, offline=True):
    lane.mkdir()
    staging = lane / "source"
    packaging = staging / "packaging"
    packaging.mkdir(parents=True)
    shutil.copyfile(PACKAGE / "guest/environment.sh", packaging / "environment.sh")
    (packaging / "k1.spec").write_text(spec_text(mode, source_spec,
                                               ["environment.sh"], raw, fresh=seal, census=True))
    name = "orderfile-k1-" + mode.lower()
    output, dist = run_gbs(lane, root, staging, gbs_cfg, raw, paths, name, offline=offline)
    receipt = pick_package(output / "RPMS", f"{name}-{VERSION}-0.{TARGET}")
    extracted_rpm = lane / "rpm"
    rpm_extract(receipt, extracted_rpm)
    evidence = lane / "evidence"
    untar(extracted_rpm / "usr/share" / name / "evidence.tar", evidence)
    return observed_lock(evidence / "tools", paths["offline_repo"] if offline else None), dist


def seal_config(raw, receipt, path):
    complete = {**raw, **receipt["inputs"], "guest_locks": receipt["guest_locks"],
                "offline_repo": receipt["offline_repo"], "fresh_lock": descriptor(path)}
    return complete


def prepare(args):
    config = args.config.resolve(strict=True)
    base = config.parent
    raw = read(config)
    need(build_mode(raw) == FRESH and "fresh_lock" not in raw, "use an unsealed FRESH_BASELINE draft")
    need(Path(args.output_config).parts == (args.output_config,) and args.output_config.endswith(".json"),
         "output config must be a .json filename in the workspace")
    target = base / args.output_config
    need(not target.exists() and not target.is_symlink(), "output configuration already exists")
    for tool in ("git", "rpm", "rpm2cpio", "cpio", "xz", "createrepo_c", "sudo", "chroot", "pgrep", "timeout"):
        need(shutil.which(tool), f"host dependency missing: {tool}")
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.session), "invalid session name")
    raw["locks_in_order"] = [str(receiver_path(base, args.heavy_lock)), str(receiver_path(base, args.gbs_lock))]
    locks = [Path(value) for value in raw["locks_in_order"]]
    need(all(path.is_file() for path in locks) and not locks[0].samefile(locks[1]), "expected two distinct locks")
    raw["window_utc"] = {"start": args.window_start, "end": args.window_end}
    if args.jobs is not None:
        raw["jobs"] = args.jobs
    if args.timeout is not None:
        raw["gbs_timeout_seconds"] = args.timeout
    need(type(raw["jobs"]) is int and 1 <= raw["jobs"] <= (os.cpu_count() or 1), "invalid Kbuild jobs")
    need(type(raw["gbs_timeout_seconds"]) is int and raw["gbs_timeout_seconds"] > 30, "invalid GBS timeout")
    need(raw["guest_llvm"] == "1", "the native kernel spec requires LLVM=1 in FRESH_BASELINE")
    need(SAFE_PATH.fullmatch(raw["guest_sdk"]), "invalid SDK path")
    kernel = receiver_path(base, args.kernel_checkout or raw["kernel_checkout"])
    gbs_cfg = receiver_path(base, args.gbs_config or raw["gbs_config"]["path"])
    gbs_cfg_sha = sha(gbs_cfg)
    gbs = receiver_path(base, raw["gbs"]["path"])
    reference = receiver_path(base, args.reference_sdk or raw["reference_sdk_rpm"]["path"])
    need(sha(reference) == PINS["kernel_sdk_rpm_sha256"] and
         package_id(reference) == f"{SDK}-{VERSION}-0.{TARGET}", "wrong reference SDK RPM")
    confirm_kernel_commit(kernel)
    admit_common(approved_path(base, raw["common_checkout"]), raw.get("common_dependency_mode", STRICT_COMMON))
    raw["kernel_checkout"] = str(kernel)
    raw["reference_sdk_rpm"] = descriptor(reference)
    root_base = receiver_path(base, raw["gbs_root_parent"])
    cache = [receiver_path(base, name) for name in args.rpm_cache]
    receipt_path = base / "inputs" / ("fresh-" + args.session)
    native_root = root_base / ("fresh-native-" + args.session)
    bootstrap_root = root_base / ("fresh-bootstrap-" + args.session)
    with locks_in_order(locks):
        version = gbs_help(gbs)
        window(raw)
        admission = resources([base, root_base], "all")
        receipt_path.mkdir(mode=0o700)
        put(receipt_path / "STATE.json", {"status": "STARTED", "resources": admission})
        try:
            staging = receipt_path / "native"
            packaging = prepare_native_source(kernel, staging)
            staged = tree(packaging)
            published = receipt_path / "published-arm-rpi4.config"
            extract_config(reference, published)
            need(sha(published) == PINS["published_config_sha256"], "reference SDK config digest differs")
            paths = {"gbs": gbs}
            bootstrap = receipt_path / "bootstrap"
            seed_lock, dist = census("A0", bootstrap, bootstrap_root, gbs_cfg, raw, paths,
                                     packaging / "linux-rpi.spec", {"srpm_payload": staged}, offline=False)
            distconf_from_worker(bootstrap_root, bootstrap, dist)
            paths["buildconf"] = bootstrap / "build.conf"
            seed_repo = receipt_path / "native-dependencies"
            needed = {name for name in seed_lock["installed_rpms"] if not name.startswith("gpg-pubkey-")}
            snapshot_rpms([bootstrap_root / "local/cache", *cache], needed, None, seed_repo)
            seed_inventory = receipt_path / "NATIVE_DEPENDENCIES.sha256"
            seed_inventory.write_text(sums(tree(seed_repo)))
            put(bootstrap / "guest.json", seed_lock)
            paths["offline_repo"] = seed_repo
            verify_tree(seed_repo, seed_inventory)
            resources([base, root_base], "A0")
            output, dist = run_gbs(receipt_path, native_root, staging, gbs_cfg, raw, paths,
                                   NATIVE, offline=True, debuginfo=True)
            verify_tree(seed_repo, seed_inventory)
            native_evidence(native_root, receipt_path, dist, raw["guest_llvm"], seed_lock)
            need(sha(receipt_path / "build.conf") == sha(paths["buildconf"]),
                 "native GBS effective buildconf differs from the bootstrap buildconf")
            native = pick_package(output / "RPMS", f"arm-rpi4-linux-kernel-{VERSION}-0.{TARGET}")
            srpm = pick_package(output / "SRPMS", f"{NATIVE}-{VERSION}-0.src")
            sdk = pick_package(output / "RPMS", f"{SDK}-{VERSION}-0.{TARGET}")
            artifacts = receipt_path / "native-rpms"
            artifacts.mkdir()
            shutil.copyfile(native, artifacts / native.name)
            source_rpm = artifacts / srpm.name
            shutil.copyfile(srpm, source_rpm)
            extracted = receipt_path / "srpm"
            rpm_extract(source_rpm, extracted)
            payload = tree(extracted)
            for name in (SOURCE_NAME, "linux-rpi.manifest"):
                need(payload[name] == staged[name], f"native SRPM does not bind the exported Git source: {name}")
            native_cfg = receipt_path / "native-sdk.config"
            extract_config(sdk, native_cfg)
            require_same_config(published, native_cfg)
            offline = receipt_path / "repo"
            snapshot_rpms([seed_repo], needed, sdk, offline)
            inventory = receipt_path / "RPM-REPOSITORY.sha256"
            inventory.write_text(sums(tree(offline)))
            sources = {"gbs": gbs, "gbs_config": gbs_cfg, "buildconf": receipt_path / "build.conf",
                       "dependency_inventory": inventory, "source_rpm": source_rpm,
                       "published_config": published, "sdk_rpm": offline / sdk.name}
            verify_tree(offline, inventory)
            paths.update(offline_repo=offline, buildconf=sources["buildconf"])
            receipt = {"status": "SEALED", "kernel_commit": PINS["kernel_commit"],
                       "gbs_version": version, "inputs": {key: descriptor(sources[key]) for key in LOCKED_KEYS},
                       "offline_repo": str(offline), "guest_llvm": raw["guest_llvm"], "guest_sdk": raw["guest_sdk"],
                       "srpm_payload": payload, "native_rpm": descriptor(artifacts / native.name),
                       "native_sdk_config": descriptor(native_cfg), "staged_native_sources": staged, "guest_locks": {}}
            for role, mode in (("kernel", "A0"), ("module", "module")):
                lane = receipt_path / ("census-" + role)
                root = root_base / ("fresh-census-" + role + "-" + args.session)
                resources([base, root_base], mode)
                observation, _ = census(mode, lane, root, gbs_cfg, raw, paths,
                                        extracted / "linux-rpi.spec", receipt)
                need(observation["tools"] == seed_lock["tools"], "formal GBS toolchain differs from native")
                lock = receipt_path / (role + "-guest.json")
                put(lock, observation)
                receipt["guest_locks"][role] = descriptor(lock)
            verify_tree(offline, inventory)
            need(sha(gbs_cfg) == gbs_cfg_sha, "approved GBS configuration changed during preparation")
            lock_path = receipt_path / "FRESH_INPUTS.json"
            put(lock_path, receipt)
            prepared = receipt_path / "handoff.prepared.json"
            put(prepared, seal_config(raw, receipt, lock_path))
            os.link(prepared, target)
            put(receipt_path / "STATE.json", {"status": "SEALED", "prepared_configuration": str(target)})
        except BaseException as error:
            put(receipt_path / "STATE.json", {"status": "FAILED", "reason": str(error)})
            raise
    print(target)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--heavy-lock", required=True)
    parser.add_argument("--gbs-lock", required=True)
    parser.add_argument("--window-start", required=True, help="approved UTC start")
    parser.add_argument("--window-end", required=True, help="approved UTC end")
    parser.add_argument("--output-config", default="handoff.fresh.json")
    parser.add_argument("--kernel-checkout")
    parser.add_argument("--gbs-config")
    parser.add_argument("--reference-sdk")
    parser.add_argument("--rpm-cache", action="append", default=[], help="extra active dependency cache to read")
    parser.add_argument("--jobs", type=int)
    parser.add_argument("--timeout", type=int, help="per-GBS-command maximum in seconds")
    args = parser.parse_args()
    verify_tree(PACKAGE, PACKAGE / "SHA256SUMS", omit={"SHA256SUMS"})
    prepare(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"K1 fresh: {error}")
