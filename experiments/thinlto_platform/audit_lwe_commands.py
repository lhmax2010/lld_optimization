#!/usr/bin/env python3
"""Compare the frozen LWE Ninja command graphs without executing build targets."""

import hashlib
import json
from pathlib import Path
import shlex
import subprocess

from prepare_and_build import HERE, ROOTS


def normalize(value):
    return value.replace(" -flto=thin", "").replace(" -fno-lto", "")


def capture(side, profile, target):
    top = HERE / "lwe" / side / "rpmbuild"
    relative = ("BUILD/lightweight-web-engine-1.5.11/out_tizen/build_29810086/"
                f"unified_{profile}/release")
    command = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
               "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOTS["lwe"]), "/",
               "--ro-bind", str(top), "/home/abuild/rpmbuild", "--proc", "/proc", "--dev", "/dev",
               "/usr/bin/ninja", "-C", "/home/abuild/rpmbuild/" + relative,
               "-t", "commands", target]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr[:2000])
    output = HERE / "lwe" / side / f"ninja-{profile}-{target}.commands.txt"
    output.write_text(result.stdout)
    return result.stdout.splitlines(), output


def main():
    summary = []
    for profile in ("tv", "common"):
        for target in ("starfish.shared_library", "starfish.executable"):
            a, a_path = capture("baseline", profile, target)
            b, b_path = capture("thinlto", profile, target)
            changed = [(i, x, y) for i, (x, y) in enumerate(zip(a, b), 1)
                       if shlex.split(normalize(x)) != shlex.split(normalize(y))]
            summary.append({"profile": profile, "target": target, "baseline_count": len(a),
                            "thinlto_count": len(b), "only_lto_toggle_diff": len(a) == len(b) and not changed,
                            "baseline_thinlto_lines": sum("-flto=thin" in x for x in a),
                            "candidate_thinlto_lines": sum("-flto=thin" in x for x in b),
                            "baseline_no_lto_lines": sum("-fno-lto" in x for x in a),
                            "candidate_no_lto_lines": sum("-fno-lto" in x for x in b),
                            "unexpected_diff_first": [{"line": i, "baseline": x[:300], "thinlto": y[:300]}
                                                      for i, x, y in changed[:5]],
                            "baseline_file": str(a_path.relative_to(HERE)),
                            "candidate_file": str(b_path.relative_to(HERE)),
                            "baseline_sha256": hashlib.sha256(a_path.read_bytes()).hexdigest(),
                            "candidate_sha256": hashlib.sha256(b_path.read_bytes()).hexdigest()})
    for profile in ("tv", "common"):
        for target in ("starfish.shared_library", "starfish.executable"):
            relative = ("BUILD/lightweight-web-engine-1.5.11/out_tizen/build_29810086/"
                        f"unified_{profile}/release/CMakeFiles/{target}.rsp")
            files = [HERE / "lwe" / side / "rpmbuild" / relative for side in ("baseline", "thinlto")]
            if all(p.is_file() for p in files):
                a, b = (p.read_text(errors="replace") for p in files)
                summary.append({"profile": profile, "target": target + ".rsp",
                                "only_lto_toggle_diff": normalize(a).split() == normalize(b).split(),
                                "baseline_sha256": hashlib.sha256(a.encode()).hexdigest(),
                                "candidate_sha256": hashlib.sha256(b.encode()).hexdigest()})
    output = HERE / "lwe/analysis/command-audit.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))
    return 0 if all(row["only_lto_toggle_diff"] for row in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())
