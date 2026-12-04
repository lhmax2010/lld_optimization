#!/usr/bin/env python3
"""Build, collect and verify Tizen ARMv7l orderfiles using GBS-produced RPMs."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/"generic"))
from arm_gate import arm_attributes, compare, states_for_file
from capture import COLLECTION, DIRECT, FIELDS, OBSERVATION, ProfileInputs, index_map, process_start, record
from core import Inputs, SCHEMA, verify_generation
from dependencies import dependency_lock
from identity import image, parse_map
from provenance import command, descriptor, need, read, sha, write
from replay import abi, layout

SOURCE_URL = "https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz"
SOURCE_SHA = "05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41"
MODES = ("llvm-bp", "google")
INFO = {"orderfile-demo": ("orderfile-demo", "liborderfile-demo.so.1"),
        "ffmpeg": ("ffmpeg", "libavcodec.so.62")}


class Workflow:
    def __init__(self, args):
        self.args = args
        self.work = args.work.resolve()
        self.conf = Path(os.environ["GBS_CONF"]).resolve(strict=True)
        self.package = args.package
        self.program, self.library = INFO[self.package]
        self.state = self.work/"prepare.json"
        self.build_dir = args.gbs_work.resolve() if args.gbs_work else self.work/"gbs"
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("LD_LIBRARY_PATH", "LD_PRELOAD", "LD_DEBUG", "LD_AUDIT", "LLVM_PROFILE_FILE")}
        self.env.update({"GBS_CONF": str(self.conf), "LC_ALL": "C"})

    def prepare(self):
        self.work.mkdir(parents=True, exist_ok=True)
        need(not self.state.exists(), "this work directory is already prepared")
        llvm = self.args.llvm.resolve(strict=True)
        tools = {}
        for name in ("ld.lld", "llvm-profdata"):
            path = llvm/"bin"/name
            version = command([path, "--version"]).stdout.strip()
            need("22.1.8" in version, "host tools must match LLVM/LLD 22.1.8")
            tools[name] = descriptor(path)
        if self.package == "ffmpeg":
            source = self.work/"ffmpeg-8.0.1.tar.xz"
            if self.args.source_tar:
                shutil.copyfile(self.args.source_tar, source)
            else:
                command(["curl", "-fsSL", "--retry", "2", "-o", source, SOURCE_URL])
            need(sha(source) == SOURCE_SHA, "FFmpeg source hash differs")
        write(self.state, {"package": self.package, "gbs_config_sha256": sha(self.conf), "tools": tools})

    def config(self):
        config = read(self.state)
        need(config["package"] == self.package and config["gbs_config_sha256"] == sha(self.conf),
             "package or GBS configuration differs")
        for tool in config["tools"].values():
            need(sha(Path(tool["path"])) == tool["sha256"], "host LLVM tool changed")
        return config

    def lane(self, mode):
        return self.build_dir/f"{self.package}-{mode}"

    def artifacts(self, mode):
        return self.lane(mode)/"extracted"

    def evidence(self, mode):
        return self.artifacts(mode)/"usr/share"/(self.package+"-evidence")

    def binary(self, mode):
        return self.artifacts(mode)/"usr/bin"/self.program

    def dso(self, mode):
        found = list((self.artifacts(mode)/"usr").glob(f"lib*/{self.library}"))
        need(len(found) == 1, f"package lacks a unique DSO: {mode}")
        return found[0]

    def build(self, mode):
        self.config()
        self.env["FFMPEG_SOURCE_TAR"] = str(self.work/"ffmpeg-8.0.1.tar.xz")
        args = [HERE/"gbs-build.sh", self.package, mode, self.build_dir]
        if mode in MODES:
            job = self.work/f"{mode}.json"
            data = Inputs(job)
            generation = self.work/"orders"/mode
            verify_generation(generation, data, dependency_lock(data))
            args.append(generation/"generation/release.order")
        lane = self.lane(mode)
        if not (lane/"rpms.txt").is_file():
            subprocess.run(args, env=self.env, check=True)
        else:
            need((lane/"config.sha256").read_text().split()[0] == sha(self.conf),
                 "existing lane used a different GBS config")
            spec = HERE.parent/f"packages/{self.package}/packaging/{self.package}.spec"
            need(sha(lane/"source/packaging"/spec.name) == sha(spec),
                 "existing build lane used a different RPM spec")
        rpms = [Path(line) for line in (lane/"rpms.txt").read_text().splitlines()]
        identified = {command(["rpm", "-qp", "--qf", "%{NAME}", p]).stdout: p for p in rpms}
        expected = (self.package, self.package+"-evidence")
        dest = self.artifacts(mode)
        dest.mkdir(exist_ok=True)
        for name in expected:
            path = identified[name]
            need(command(["rpm", "-qp", "--qf", "%{ARCH}", path]).stdout == "armv7l", "RPM is not armv7l")
            source = subprocess.run(["rpm2cpio", path], stdout=subprocess.PIPE, check=True).stdout
            subprocess.run(["cpio", "--extract", "--make-directories", "--no-absolute-filenames", "--unconditional", "--quiet"],
                           input=source, cwd=dest, check=True)
        need((self.evidence(mode)/"mode").read_text().strip() == mode, "GBS lane emitted a stale mode")
        ref = self.evidence(mode)/self.library
        need(sha(ref) == sha(self.dso(mode)), "RPM ELF differs from unstripped reference")
        image(ref, 3)
        attrs = arm_attributes(ref, "readelf")
        inputs = sorted(self.evidence(mode).rglob("*.o"))
        need(inputs, "GBS object evidence is missing")
        source_attrs = arm_attributes(inputs[0], "readelf", require_neon=True)
        write(lane/"artifacts.json", {"mode": mode, "rpm": {k: descriptor(identified[k]) for k in expected},
                                    "dso": descriptor(self.dso(mode)), "build_id": image(ref, 3)[0],
                                    "attributes": attrs, "input_attributes": source_attrs})

    def sysroot(self):
        root = self.lane("training")/"GBS-ROOT/local/BUILD-ROOTS"
        matches = list(root.glob("scratch.armv7l.*"))
        need(len(matches) == 1, "provide the unique GBS Training runtime root")
        return matches[0]

    def guest(self, mode, args, *, dso_mode=None, profile=None, log=None):
        runtime = dso_mode or mode
        dso = self.dso(runtime)
        dirs = [dso.parent]
        if runtime != mode:
            isolated = self.lane(runtime)/"codec-only"
            isolated.mkdir(exist_ok=True)
            target = isolated/self.library
            if not target.is_symlink():
                target.symlink_to(dso)
            need(target.resolve() == dso.resolve(), "codec-only deployment resolves to a different ELF")
            dirs = [isolated, self.dso(mode).parent]
        actual = ":".join(map(str, dirs))
        argv = ["qemu-arm-static", "-cpu", "cortex-a15", "-L", self.sysroot(), "-E", "LD_LIBRARY_PATH="+actual]
        if log:
            argv += ["-E", "LD_DEBUG=libs"]
        if profile:
            argv += ["-E", "LLVM_PROFILE_FILE="+str(profile)]
        return [*argv, self.binary(mode), *args]

    def make_media(self):
        if self.package == "orderfile-demo":
            return
        dest = self.work/"media"
        dest.mkdir()
        for name, pattern, frames in (("training-a", "testsrc2", 24), ("training-b", "smptebars", 18),
                                      ("held-out", "testsrc2", 30)):
            path = dest/f"{name}.m2v"
            with TemporaryDirectory(dir=dest) as scratch:
                profile = Path(scratch)/"media-%b-%p.profraw"
                subprocess.run(self.guest("training", ["-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    f"{pattern}=size=160x96:rate=24", "-frames:v", str(frames), "-threads", "1",
                    "-c:v", "mpeg2video", "-f", "mpeg2video", "-y", path], profile=profile), env=self.env, check=True)

    def workload(self, mode, scenario, output, *, dso_mode=None):
        if self.package == "orderfile-demo":
            route, num, expected = {"training-a": ("east", 4, "19"), "training-b": ("west", 7, "36"),
                                    "held-out": ("held-out", 9, "46 34")}[scenario]
            return [self.dso(dso_mode or mode), route, str(num)], expected
        return ["-nostdin", "-v", "error", "-threads", "1", "-i", self.work/"media"/f"{scenario}.m2v",
                "-pix_fmt", "yuv420p", "-threads", "1", "-c:v", "rawvideo", "-f", "rawvideo", "-y", output], None

    def run_workload(self, mode, scenario, root, *, dso_mode=None, profile=None, observe=False):
        log = root/f"{scenario}.loader.log"
        output = root/f"{scenario}.yuv"
        args, expected = self.workload(mode, scenario, output, dso_mode=dso_mode)
        argv = self.guest(mode, args, dso_mode=dso_mode, profile=profile, log=log)
        with log.open("w") as stderr, subprocess.Popen(argv, env=self.env, stdout=subprocess.PIPE,
                                                        stderr=stderr, text=True) as proc:
            ticks = process_start(proc.pid) if observe else None
            stdout, _ = proc.communicate()
            need(proc.returncode == 0, f"ARM workload failed. Inspect {log}")
        dso = self.dso(dso_mode or mode)
        loaded = re.findall(r"calling init:\s+(\S+)\s*$", log.read_text(), re.M)
        need([Path(p).resolve() for p in loaded if Path(p).name == self.library] == [dso.resolve()],
             f"unexpected loaded codec. Inspect {log}")
        if expected is not None:
            need(stdout.strip() == expected, "independent demo oracle mismatch")
            result = {"stdout": stdout.strip()}
        else:
            width, height = 160, 96
            frame_bytes = width*height*3//2
            expected_frames = {"training-a":24, "training-b":18, "held-out":30}[scenario]
            need(output.stat().st_size == expected_frames*frame_bytes, "unexpected decoded I420 frame count")
            result = {"frames": expected_frames, "i420_sha256": sha(output)}
        return result, proc.pid, ticks

    def collect(self):
        config = self.config()
        raw = self.work/"profiles/raw"
        raw.mkdir(parents=True)
        collection_id = uuid4().hex
        build_id = image(self.dso("training"), 3)[0]
        records = []
        tool = config["tools"]["llvm-profdata"]["path"]
        for index, scenario in enumerate(("training-a", "training-b"), 1):
            _, pid, ticks = self.run_workload("training", scenario, raw, profile=raw/f"{scenario}-%b-%p.profraw",
                                             observe=True)
            capture, = raw.glob(f"{scenario}-*-{pid}.profraw")
            row = record(tool, capture, build_id, collection_id, str(index), f"{pid}:{ticks}", scenario)
            observation = raw/f"{scenario}.observation.json"
            write(observation, {"schema": OBSERVATION, "record": {k: row[k] for k in FIELDS},
                                "pid": pid, "start_ticks": ticks, "raw_name": capture.name})
            records.append({**row, "observation": descriptor(observation)})
            print(f"Captured {capture} | SHA256 {row['raw_profile_sha256']}")
        write(raw/"collection.json", {"schema": COLLECTION, "collection_id": collection_id,
                                      "source": DIRECT, "build_id": build_id, "records": records})

    def profile(self):
        root = self.work/"profiles"
        collection = root/"raw/collection.json"
        meta = read(collection)
        result = root/"merged/temporal.profdata"
        return {"format": "profdata", "collection": descriptor(collection), "indexed": descriptor(result),
                "index": descriptor(result.with_name("index.json"))}, meta

    def merge(self):
        config = self.config()
        root = self.work/"profiles"
        collection = root/"raw/collection.json"
        meta = read(collection)
        dest = root/"merged"
        dest.mkdir()
        raw = ProfileInputs(root, {"format": "profraw", "collection": descriptor(collection)}, meta["build_id"])
        with TemporaryDirectory(dir=dest) as scratch:
            merged, _, details = raw.native(config["tools"]["llvm-profdata"]["path"], Path(scratch))
            shutil.copyfile(merged, dest/"temporal.profdata")
        write(dest/"index.json", index_map(collection, dest/"temporal.profdata", meta["records"]))
        write(dest/"merge.json", details)

    def side(self, mode):
        ev = self.evidence(mode)
        linked, mapping = ev/self.library, ev/"final.map"
        recorded = Path((ev/"build-cwd.txt").read_text().strip())
        objects = {}
        for row in parse_map(mapping.read_text()).values():
            name, _ = row.input.rsplit(":(", 1)
            path = Path(name)
            if path.is_absolute():
                if not path.is_relative_to(recorded):
                    continue
                path = path.relative_to(recorded)
            obj = ev/path
            dep = obj.with_suffix(".d")
            if path.suffix != ".o" or not dep.is_file() or not obj.is_file():
                continue
            if name in objects:
                continue
            rule = dep.read_text().replace("\\\n", " ").splitlines()[0]
            lhs, rhs = rule.split(":",1)
            target, = shlex.split(lhs)
            source = Path(shlex.split(rhs)[0])
            if source.is_absolute():
                source = source.relative_to(recorded)
            target = Path(target)
            if target.is_absolute():
                target = target.relative_to(recorded)
            need(target == path and (ev/source).is_file(), f"make depfile does not bind source and object: {name}")
            # Generic checks a Make rule against the extracted paths. Keep original .d and publish the normalized rule separately.
            adjusted = ev/(path.with_suffix(".input.d"))
            expected = f"{path}: {source}\n"
            if adjusted.exists():
                need(adjusted.read_text() == expected, "normalized depfile changed")
            else:
                adjusted.write_text(expected)
            objects[name] = {"map_label": name, "object": descriptor(obj), "tu":
                             {"cwd": str(ev), "id": str(source), "source": descriptor(ev/source),
                              "depfile": descriptor(adjusted), "original_depfile": descriptor(dep),
                              "build_cwd": str(recorded)}}
        need(objects, f"GBS evidence lacks object/TU bindings: {mode}")
        return {"elf": descriptor(linked), "map": descriptor(mapping), "build_id": image(linked, 3)[0],
                "objects": list(objects.values())}

    def generate(self):
        config = self.config()
        profile, _ = self.profile()
        train, release = self.side("training"), self.side("baseline")
        release["closure"] = descriptor(self.evidence("baseline")/"link-inputs.tar")
        plan = {"schema": SCHEMA, "dso_name": self.library, "profile": profile, "training": train,
                "release": release, "tools": {"llvm_profdata": config["tools"]["llvm-profdata"],
                                              "lld": config["tools"]["ld.lld"]},
                "identity_proofs": {f"{role}_{field}": path for role, mode in (("training", "training"), ("release", "baseline"))
                                    for field, path in (("root", str(self.evidence(mode))),
                                                       ("dwarf_root", (self.evidence(mode)/"build-cwd.txt").read_text().strip()))}}
        for mode in MODES:
            manifest = self.work/f"{mode}.json"
            write(manifest, {**plan, "strategy": mode})
            subprocess.run([sys.executable, "-B", HERE/"generic/core.py", "generate", "--manifest", manifest,
                            "--out", self.work/"orders"/mode], check=True)
            folder = self.work/"orders"/mode/"generation"
            receipt = read(folder/"generation.json")
            for order in ("native.order","release.order"):
                print(f"{folder/order} | SHA256 {receipt['outputs'][order]}")
            selected = (folder/"release.order").read_text().splitlines()
            source_states = states_for_file(self.dso("training"), set(selected))
            final_states = states_for_file(self.dso("baseline"), set(selected))
            need(set(final_states) == set(selected) and all(final_states[n] == state for n, state in source_states.items()),
                 "training and release instruction states differ")
            print(receipt["coverage"])

    def relink(self):
        for mode in MODES:
            self.build(mode)

    def locked_rpm_sizes(self, mode):
        lane = self.lane(mode)
        artifacts = read(lane/"artifacts.json")["rpm"]
        isolated = [Path(line) for line in (lane/"rpms.txt").read_text().splitlines()]
        sizes = {}
        for name, artifact in artifacts.items():
            candidates = [path for path in isolated
                          if path.name == Path(artifact["path"]).name and path.is_file()]
            need(len(candidates) == 1 and sha(candidates[0]) == artifact["sha256"],
                 "preserved GBS RPM differs from build receipt")
            sizes[name] = candidates[0].stat().st_size
        return sizes

    def verify(self):
        summaries = {}
        for mode in MODES:
            data = Inputs(self.work/f"{mode}.json")
            publication = self.work/"orders"/mode
            generation, generation_sha = verify_generation(publication, data, dependency_lock(data))
            order = publication/"generation/release.order"
            names = order.read_text().splitlines()
            need(sha(self.evidence(mode)/"selected.order") == sha(order), "GBS used the wrong Orderfile")
            lock = self.evidence("baseline")/"link-inputs.tar"
            current = self.evidence(mode)/"link-inputs.tar"
            closure = closure_contents(lock)
            changed = closure_contents(current, sha(order))
            need(closure[0] == changed[0] and closure[1] == changed[1], "GBS compilation or closing link inputs differ")
            base = self.evidence("baseline")
            candidate = self.evidence(mode)
            base_elf, ordered_elf = base/self.library, candidate/self.library
            need(abi(base_elf, "readelf") == abi(ordered_elf, "readelf"), "dynamic ABI changed")
            arm = compare((base_elf, base/"final.map"), (ordered_elf, candidate/"final.map"), names, "readelf")
            sandbox = self.work/"results"/mode
            sandbox.mkdir(parents=True, exist_ok=True)
            for label, ev in (("baseline", base), ("ordered", candidate)):
                path = sandbox/label
                path.mkdir(exist_ok=True)
                for label, source in ((self.library, ev/self.library), ("link.map", ev/"final.map")):
                    target = path/label
                    if not target.is_symlink():
                        target.symlink_to(source)
                    need(target.resolve() == source.resolve(), "verification input paths changed")
            actual = layout(sandbox, self.library, names, "readelf")
            summaries[mode] = {"generation_sha256": generation_sha, "coverage": generation["coverage"], "arm": arm,
                               "layout": actual, "rpm_bytes": {
                                   m: self.locked_rpm_sizes(m)[self.package]
                                   for m in ("baseline", mode)}}
            for scenario in ("training-a", "training-b", "held-out"):
                first, *_ = self.run_workload("baseline", scenario, sandbox/"baseline")
                second, *_ = self.run_workload("baseline", scenario, sandbox/"ordered", dso_mode=mode)
                need(first == second, f"functional holdout differs: {scenario}")
                summaries[mode].setdefault("oracle", {})[scenario] = second
        write(self.work/"results/comparison.json", summaries)


def closure_contents(path, order_sha=None):
    with tarfile.open(path) as stream:
        files = {}
        response = None
        for member in stream.getmembers():
            if not member.isfile():
                continue
            key = member.name.partition("/")[2]
            content = stream.extractfile(member).read()
            if key == "response.txt":
                args = iter(shlex.split(content.decode()))
                response, orders = [], []
                for arg in args:
                    if arg == "--symbol-ordering-file":
                        orders.append(next(args))
                    elif arg.startswith("--symbol-ordering-file="):
                        orders.append(arg.split("=", 1)[1])
                    else:
                        response.append(arg)
            else:
                need(key not in files, "duplicate archived LLD input")
                files[key] = sha256(content).hexdigest()
    need(response and files, "incomplete LLD closure")
    if order_sha:
        need(len(orders) == 1 and files.pop(orders[0], None) == order_sha,
             "archived Orderfile differs from the validated Generation")
    else:
        need(not orders, "baseline archive has an Orderfile")
    return response, files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("prepare","build-training","make-media","collect","merge",
                                      "build-release","generate","relink","verify","benchmark","run"))
    cli.add_argument("package", choices=INFO)
    cli.add_argument("--work", type=Path, required=True)
    cli.add_argument("--gbs-work", type=Path, help="explicit isolated GBS lane directory")
    cli.add_argument("--llvm", type=Path, help="host LLVM 22.1.8 installation")
    cli.add_argument("--source-tar", type=Path, help="optional verified upstream FFmpeg archive")
    args = cli.parse_args()
    plan = Workflow(args)
    actions = {"prepare": plan.prepare, "build-training": lambda: plan.build("training"),
               "make-media": plan.make_media, "collect": plan.collect, "merge": plan.merge,
               "build-release": lambda: plan.build("baseline"), "generate": plan.generate,
               "relink": plan.relink, "verify": plan.verify}
    if args.stage == "benchmark":
        need((plan.work/"results/comparison.json").is_file(), "verified real GBS variants are required")
        print(plan.work/"results/comparison.json")
        print("Static metrics above. Physical-device performance is not measured by this host command.")
    elif args.stage == "run":
        for action in actions.values():
            action()
    else:
        actions[args.stage]()
