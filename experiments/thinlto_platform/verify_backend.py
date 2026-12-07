#!/usr/bin/env python3
"""Diagnostic relink of frozen ThinLTO objects; the packaged ELF is untouched."""

import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prepare_and_build import ROOTS  # noqa: E402


def main(package):
    if package == "libphonenumber":
        return verify_libphonenumber()
    if package == "lwe":
        return verify_lwe()
    assert package == "nsjail"
    side = HERE / package / "thinlto"
    build = side / "rpmbuild/BUILD/nsjail-3.0.20210707"
    lines = (side / "build.log").read_text(errors="replace").splitlines()
    links = []
    for line in lines:
        if not line.startswith("armv7l-tizen-linux-gnueabi-clang++"):
            continue
        args = shlex.split(line)
        if "-o" in args and args[args.index("-o") + 1] == "nsjail":
            links.append(args)
    assert len(links) == 1, len(links)
    args = links[0]
    args[args.index("-o") + 1] = "/home/abuild/rpmbuild/OTHER/nsjail-diagnostic"
    args.append("-Wl,--save-temps")
    cache = side / "rpmbuild/OTHER/thinlto-cache"
    cache.mkdir(exist_ok=True)
    args.append("-Wl,--thinlto-cache-dir=/home/abuild/rpmbuild/OTHER/thinlto-cache")
    command = [
        "/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
        "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOTS[package]), "/",
        "--bind", str(side / "rpmbuild"), "/home/abuild/rpmbuild",
        "--bind", str(side / "var-tmp"), "/var/tmp", "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/tmp", "--setenv", "HOME", "/home/abuild", "--setenv", "TMPDIR", "/tmp",
        "/bin/sh", "-c", "cd /home/abuild/rpmbuild/BUILD/nsjail-3.0.20210707 && exec " + shlex.join(args),
    ]
    (side / "diagnostic-command.json").write_text(json.dumps(command, indent=2) + "\n")
    result = subprocess.run(["/usr/bin/strace", "-f", "-s", "100000", "-e", "execve", "-o",
                             str(side / "diagnostic-execve.log"), *command],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    (side / "diagnostic.log").write_bytes(result.stdout)
    files = [{"name": p.name, "bytes": p.stat().st_size} for p in sorted((side / "rpmbuild/OTHER").glob("nsjail-diagnostic*"))]
    cached = [{"name": p.name, "bytes": p.stat().st_size} for p in sorted(cache.iterdir()) if p.is_file()]
    summary = {"exit_code": result.returncode, "files": files, "thinlto_cache": cached,
               "index_generated": any(x["name"].endswith(".index.bc") for x in files),
               "backend_cache_objects": [x for x in cached if x["name"].startswith("llvmcache-")]}
    (side / "backend-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))
    return result.returncode


def verify_libphonenumber():
    package = "libphonenumber"
    side = HERE / package / "thinlto"
    build = side / "rpmbuild/BUILD/libphonenumber"
    cache = side / "rpmbuild/OTHER/thinlto-cache"
    cache.mkdir(exist_ok=True)
    results = []
    for target, original in (("geocoding-shared", "libgeocoding.so.7.0"),
                             ("phonenumber-shared", "libphonenumber.so.7.0")):
        link_file = build / f"CMakeFiles/{target}.dir/link.txt"
        args = shlex.split(link_file.read_text())
        assert args[args.index("-o") + 1] == original
        name = original.replace(".so.7.0", "-diagnostic")
        args[args.index("-o") + 1] = "/home/abuild/rpmbuild/OTHER/" + name
        args.extend(["-Wl,--save-temps", "-Wl,--thinlto-cache-dir=/home/abuild/rpmbuild/OTHER/thinlto-cache"])
        command = [
            "/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
            "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOTS[package]), "/",
            "--bind", str(side / "rpmbuild"), "/home/abuild/rpmbuild",
            "--bind", str(side / "var-tmp"), "/var/tmp", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--setenv", "HOME", "/home/abuild", "--setenv", "TMPDIR", "/tmp",
            "/bin/sh", "-c", "cd /home/abuild/rpmbuild/BUILD/libphonenumber && exec " + shlex.join(args),
        ]
        (side / f"diagnostic-{target}-command.json").write_text(json.dumps(command, indent=2) + "\n")
        output = subprocess.run(["/usr/bin/strace", "-f", "-s", "100000", "-e", "execve", "-o",
                                 str(side / f"diagnostic-{target}-execve.log"), *command],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        (side / f"diagnostic-{target}.log").write_bytes(output.stdout)
        files = [{"name": p.name, "bytes": p.stat().st_size} for p in sorted((side / "rpmbuild/OTHER").glob(name + "*"))]
        results.append({"target": target, "exit_code": output.returncode,
                        "index_generated": any(x["name"].endswith(".index.bc") for x in files),
                        "files": files})
        if output.returncode:
            break
    cache_files = [{"name": p.name, "bytes": p.stat().st_size} for p in cache.iterdir() if p.is_file()]
    summary = {"results": results, "backend_cache_object_count": sum(x["name"].startswith("llvmcache-") for x in cache_files),
               "backend_cache_bytes": sum(x["bytes"] for x in cache_files if x["name"].startswith("llvmcache-"))}
    (side / "backend-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))
    return 0 if len(results) == 2 and all(x["exit_code"] == 0 and x["index_generated"] for x in results) and summary["backend_cache_object_count"] else 1


def verify_lwe():
    from audit_lwe_commands import capture

    package = "lwe"
    side = HERE / package / "thinlto"
    cache = side / "rpmbuild/OTHER/thinlto-cache"
    cache.mkdir(exist_ok=True)
    results = []
    for profile in ("common", "tv"):
        lines, _ = capture("thinlto", profile, "starfish.shared_library")
        link = lines[-1].strip()
        assert link.startswith(": && ") and link.endswith(" && :"), link[:150]
        args = shlex.split(link[len(": && "):-len(" && :")])
        assert "-o" in args and "@CMakeFiles/starfish.shared_library.rsp" in args
        name = f"lwe-{profile}-diagnostic.so"
        args[args.index("-o") + 1] = "/home/abuild/rpmbuild/OTHER/" + name
        args.extend(["-Wl,--save-temps", "-Wl,--thinlto-cache-dir=/home/abuild/rpmbuild/OTHER/thinlto-cache"])
        release = ("/home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11/"
                   f"out_tizen/build_29810086/unified_{profile}/release")
        command = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
                   "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOTS[package]), "/",
                   "--bind", str(side / "rpmbuild"), "/home/abuild/rpmbuild",
                   "--bind", str(side / "var-tmp"), "/var/tmp", "--proc", "/proc", "--dev", "/dev",
                   "--tmpfs", "/tmp", "--setenv", "HOME", "/home/abuild", "--setenv", "TMPDIR", "/tmp",
                   "/bin/sh", "-c", "cd " + shlex.quote(release) + " && exec " + shlex.join(args)]
        (side / f"diagnostic-{profile}-command.json").write_text(json.dumps(command, indent=2) + "\n")
        output = subprocess.run(["/usr/bin/strace", "-f", "-s", "100000", "-e", "execve", "-o",
                                 str(side / f"diagnostic-{profile}-execve.log"), *command],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800)
        (side / f"diagnostic-{profile}.log").write_bytes(output.stdout)
        files = [{"name": p.name, "bytes": p.stat().st_size} for p in sorted((side / "rpmbuild/OTHER").glob(name + "*"))]
        results.append({"target": profile, "exit_code": output.returncode,
                        "index_generated": any(x["name"].endswith(".index.bc") for x in files),
                        "files": files})
        if output.returncode:
            break
    cache_files = [{"name": p.name, "bytes": p.stat().st_size} for p in cache.iterdir() if p.is_file()]
    summary = {"results": results, "backend_cache_object_count": sum(x["name"].startswith("llvmcache-") for x in cache_files),
               "backend_cache_bytes": sum(x["bytes"] for x in cache_files if x["name"].startswith("llvmcache-"))}
    (side / "backend-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))
    return 0 if len(results) == 2 and all(x["exit_code"] == 0 and x["index_generated"] for x in results) and summary["backend_cache_object_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
