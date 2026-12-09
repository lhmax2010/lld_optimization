"""Complete the three narrowly scoped RPM digest checks against the retained GBS worker."""

from pathlib import Path
import re
import subprocess

from guest_checks import classify_verify, DEFERRED
from support import need, read, sha

# With sudo, execute a fixed read-only program under the system interpreter. Do not run
# repository files as root. Open from / by directory descriptors and refuse all symlinks.
READ_DIGEST = """\
import hashlib
import os
import stat
import sys

algorithm, path = sys.argv[1:]
parts = path.split('/')
if parts[0] or any(part in ('', '.', '..') for part in parts[1:]):
    raise ValueError('invalid guest path')
dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
directory = os.open('/', dir_flags)
try:
    for component in parts[1:-1]:
        child = os.open(component, dir_flags, dir_fd=directory)
        os.close(directory)
        directory = child
    fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, 'rb') as source:
        start = os.fstat(fd)
        if not stat.S_ISREG(start.st_mode):
            raise ValueError('expected a regular guest file')
        hasher = hashlib.new(algorithm)
        for block in iter(lambda: source.read(1024 * 1024), b''):
            hasher.update(block)
        end = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
        fields = ('st_dev', 'st_ino', 'st_mode', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
        if any(getattr(start, field) != getattr(end, field) for field in fields):
            raise ValueError('guest file changed while hashing')
        print(hasher.hexdigest())
finally:
    os.close(directory)
"""


def verify_sdk_on_host(sdk, evidence, worker, *, use_sudo=False):
    receipt_path = evidence / "sdk-rpm-verify.json"
    receipt = read(receipt_path)
    need(isinstance(receipt, dict) and set(receipt) == {"returncode", "stdout", "stderr", "deferred", "status"},
         "invalid SDK RPM verify receipt")
    expected = sdk["recheck_digests"]
    allowed = {sdk["guest_sdk"] + "/" + name for name in DEFERRED}
    need(expected.keys() <= allowed, "SDK digest inventory contains an unapproved path")
    deferred = classify_verify(receipt["returncode"], receipt["stdout"], receipt["stderr"], expected)
    status = "PENDING_HOST" if deferred else "GUEST_COMPLETE"
    need(receipt["deferred"] == deferred and receipt["status"] == status, "SDK RPM verify receipt is inconsistent")
    need(worker.is_absolute() and worker.parent.name == "BUILD-ROOTS" and
         re.fullmatch(r"scratch\.armv7l\.\d+", worker.name), "invalid retained GBS worker path")
    helper = ["/usr/bin/python3", "-I", "-S", "-c", READ_DIGEST]
    method = "HOST_READ_ONLY"
    if use_sudo:
        helper = ["/usr/bin/sudo", "-n", "--", *helper]
        method = "HOST_SUDO_READ_ONLY"
    checked = {}
    for guest_path in deferred:
        info = expected[guest_path]
        actual_path = worker / Path(guest_path).relative_to("/")
        actual = subprocess.run([*helper, info["algorithm"], str(actual_path)], capture_output=True, text=True)
        need(actual.returncode == 0 and not actual.stderr,
             f"unable to read the retained SDK file {guest_path}; check host permissions and worker retention")
        value = actual.stdout.strip()
        need(value == info["digest"], f"SDK guest file digest mismatch: {guest_path}")
        checked[guest_path] = {**info, "observed": value}
    return {"status": "PASS", "guest_status": status, "method": method if deferred else "GUEST_RPM_VERIFY",
            "sdk_rpm_sha256": sdk["rpm_sha256"], "sdk_header_sha256": sdk["header_sha256"],
            "guest_verify_receipt_sha256": sha(receipt_path), "host_checked": checked}
