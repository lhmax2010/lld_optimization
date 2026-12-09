"""Source and SDK checks shared with the Tizen guest. Uses Python 3.5 APIs."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import sys

SDK_NAME = "arm-rpi4-linux-kernel-devel"
DEFERRED = (".config.old", "arch/arm/vdso/vdso.so", "arch/arm/vdso/vdso.so.dbg")
ALGORITHMS = {"1": "md5", "2": "sha1", "8": "sha256", "9": "sha384", "10": "sha512", "11": "sha224"}
SOURCE_ROW = re.compile(r"([0-9a-f]{64})  ([A-Za-z0-9_.+-]+)\n")
# RPM prints a fixed nine-character result, an optional attribute, and the file name.
VERIFY_ROW = re.compile(r"\.\.\?\.{6}[ \t]+(?:c[ \t]+)?([^\s]+)\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path, algorithm="sha256"):
    hasher = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_sources(folder, receipt):
    require(stat.S_ISREG((folder / receipt).lstat().st_mode), "Source receipt is not a regular file")
    lines = (folder / receipt).read_bytes().decode("ascii").splitlines(keepends=True)
    require(lines, "empty Source receipt")
    seen = set()
    for line in lines:
        row = SOURCE_ROW.fullmatch(line)
        require(row, "malformed Source SHA256 record")
        expected, name = row.groups()
        require(name not in seen and name not in (".", "..", receipt), "duplicate or invalid Source: " + name)
        path = folder / name
        require(path.exists() and stat.S_ISREG(path.lstat().st_mode), "missing or non-regular Source: " + name)
        require(digest(path) == expected, "Source SHA256 mismatch: " + name)
        seen.add(name)
    require(seen | {receipt} == {path.name for path in folder.iterdir()}, "unexpected or unlisted Source")


def sdk_digest_rows(header, sdk):
    """Read the allowlist digests only from the locked original RPM inventory."""
    lines = header.decode().splitlines()
    files = {}
    wanted = {sdk + "/" + relative for relative in DEFERRED}
    for line in lines[2:]:
        name, sep, value = line.partition("\t")
        require(sep and name not in files and "\t" not in value, "malformed or duplicate SDK header file entry")
        files[name] = value
    algorithm = ALGORITHMS.get(lines[1]) if len(lines) > 1 else None
    return {path: {"algorithm": algorithm, "digest": files[path]} for path in sorted(wanted & files.keys())}


def classify_verify(code, stdout, stderr, expected):
    require(type(code) is int and isinstance(stdout, str) and stderr == "", "unexpected rpm -V diagnostics")
    if code == 0 and stdout == "":
        return []
    require(code == 1 and stdout.endswith("\n"), "unexpected rpm -V status/output")
    deferred = set()
    for line in stdout[:-1].split("\n"):
        row = VERIFY_ROW.fullmatch(line)
        require(row, "unapproved rpm -V finding: " + line)
        path = row.group(1)
        require(path in expected and path not in deferred, "unapproved rpm -V finding: " + line)
        info = expected[path]
        require(info["algorithm"] and re.fullmatch(r"[0-9a-f]+", info["digest"]) and
                len(info["digest"]) == 2 * hashlib.new(info["algorithm"]).digest_size,
                "unusable SDK RPM digest for: " + path)
        deferred.add(path)
    require(deferred, "no deferred findings from failed rpm -V")
    return sorted(deferred)


def verify_sdk(payload, sdk, evidence):
    header = subprocess.run(["rpm", "-qf", "--qf", (payload / "sdk-query.txt").read_text(), sdk + "/Makefile"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    header_sha = hashlib.sha256(header.stdout).hexdigest()
    require(not header.stderr and header_sha == (payload / "sdk-header.sha256").read_text().strip(),
            "installed SDK header differs from the pinned package")
    (evidence / "sdk-header.sha256").write_text(header_sha + "\n")
    result = subprocess.run(["rpm", "-V", "--nodeps", "--noscripts", SDK_NAME],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout, stderr = result.stdout.decode("utf-8"), result.stderr.decode("utf-8")
    # Preserve the original diagnostics in the private GBS log even on failure.
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    deferred = classify_verify(result.returncode, stdout, stderr, sdk_digest_rows(header.stdout, sdk))
    receipt = {"returncode": result.returncode, "stdout": stdout, "stderr": stderr, "deferred": deferred,
               "status": "PENDING_HOST" if deferred else "GUEST_COMPLETE"}
    (evidence / "sdk-rpm-verify.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
    if deferred:
        print("SDK verification PENDING_HOST: {} file digest(s) require a host recheck".format(len(deferred)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    sources = commands.add_parser("sources")
    sources.add_argument("folder", type=Path)
    sources.add_argument("receipt")
    sdk = commands.add_parser("sdk")
    sdk.add_argument("payload", type=Path)
    sdk.add_argument("sdk")
    sdk.add_argument("evidence", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "sources":
            verify_sources(args.folder, args.receipt)
        elif args.command == "sdk":
            verify_sdk(args.payload, args.sdk, args.evidence)
        else:
            parser.error("a check is required")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit("K1 guest check: {}".format(error))


if __name__ == "__main__":
    main()
