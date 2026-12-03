"""Repeat only the frozen threshold controls with intentional ICF disabled."""
import json

from run_poc import ROOT, PLAN, Runner, check_frozen, digest, dump


def repeat_controls():
    check_frozen()
    receipt = json.loads((ROOT / "g0/threshold-addon.json").read_text())
    if receipt["status"] != "PASS" or digest(ROOT / "run_threshold_control.py") != receipt["runner_sha256"]:
        raise SystemExit("Supplementary G0 did not pass.")
    runner = Runner()
    base = ROOT / "runs/threshold_boundary"
    base.mkdir()
    for name in PLAN["controls"]["threshold"]:
        source = ROOT / f"runs/threshold_{name}/B0/r1/argv.json"
        old = json.loads(source.read_text())
        assert digest(source) == receipt["argv_sha256"][name]
        assert digest(ROOT / old[-1]) == receipt["objects_sha256"][name]
        argv = [a if a != "--icf=all" else "--icf=none" for a in old]
        assert sum(a != b for a, b in zip(argv, old)) == 1
        folder = base / name
        runner.invoke("ld.lld", argv, folder, "link")
        dump(folder / "link-hashes.json", {name: digest(folder / name)
             for name in ("layout.map", "result.elf", "stdout.txt", "stderr.txt")})
    assert runner.links == receipt["max_links"] and runner.assemblies == 0


if __name__ == "__main__":
    repeat_controls()
