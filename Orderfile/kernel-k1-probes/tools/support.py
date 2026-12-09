"""Common host helpers for the two K1 GBS probes."""
from configparser import ConfigParser
from contextlib import ExitStack, contextmanager
import fcntl
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "tools/vendored"))
from provenance import need, read, sha, write


def run(args, **options):
    return subprocess.run([str(arg) for arg in args], check=True, **options)


def out(args, **options):
    return run(args, stdout=subprocess.PIPE, text=True, **options).stdout.strip()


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


def resources(paths):
    jobs = subprocess.run(["pgrep", "-x", "gbs"], capture_output=True, text=True, check=False)
    need(jobs.returncode == 1, "active GBS process detected or inventory unavailable")
    disk = {str(path): round(shutil.disk_usage(path).free / 2**30, 2) for path in paths}
    memory = int(re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)[1])
    pressure = float(re.search(r"^full .*?avg60=(\S+)", Path("/proc/pressure/io").read_text(), re.M)[1])
    # The build and the retained private artifact tree can live on different filesystems.
    need(min(disk.values()) >= 50 and memory >= 10 * 1024**2 and pressure <= 20,
         f"resource preflight failed: free GiB={disk}, memory KiB={memory}, I/O full avg60={pressure}")
    return {"free_gib": disk, "mem_available_kib": memory, "io_full_avg60": pressure}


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
        need(not safe.is_absolute() and ".." not in safe.parts and safe.parts and
             mode.startswith(("-", "d")), "unsafe RPM payload")
    with subprocess.Popen(["rpm2cpio", str(rpm)], stdout=subprocess.PIPE) as source:
        try:
            run(["cpio", "-idm", "--quiet", "--no-absolute-filenames"], cwd=directory, stdin=source.stdout)
        finally:
            source.stdout.close()
        need(source.wait() == 0, "rpm2cpio failed")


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
