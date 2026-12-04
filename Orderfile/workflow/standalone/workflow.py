#!/usr/bin/env python3
"""Native FFmpeg Orderfile from upstream sources and LLVM 22.1.8."""
import argparse
from collections import Counter
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import csv
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from uuid import uuid4

from evidence import (abi_signature, bind_order, elf_summary, file_sha, layout_report,
                      need, native_traces, order_names, write_json)

HERE = Path(__file__).resolve().parent
VERSION = "8.0.1"
LLVM = "22.1.8"
SOURCE_SHA = "05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41"
SOURCE_URL = f"https://ffmpeg.org/releases/ffmpeg-{VERSION}.tar.xz"
TOOLS = ("clang", "ld.lld", "llvm-profdata", "llvm-ar", "llvm-nm", "llvm-ranlib")
CODEC = "libavcodec.so.62"
VIDEO = {
    "training-a": ("testsrc2", 160, 96, 24),
    "training-b": ("testsrc2", 192, 128, 18),
    "held-out": ("smptebars", 224, 128, 30),
}
STAGES = ("prepare", "build-training", "make-media", "collect", "merge",
          "build-release", "generate", "relink", "verify")


def command(argv, *, cwd=None, env=None, log=None, capture=False):
    cmd = list(map(str, argv))
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("wb") as stream:
            stream.write(("$ " + shlex.join(cmd) + "\n").encode())
            stream.flush()
            result = subprocess.run(cmd, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
        need(result.returncode == 0, f"exit {result.returncode}; see {log}")
    else:
        return subprocess.check_output(cmd, cwd=cwd, env=env, text=True) if capture else subprocess.run(
            cmd, cwd=cwd, env=env, check=True)


def extract(archive, dest):
    with tarfile.open(archive) as stream:
        stream.extractall(dest, filter="data")


def publish_tree(staged, dest):
    """Publish a complete tree atomically on Linux, including replacement."""
    if not dest.exists():
        staged.rename(dest)
        return
    # Exchange leaves the previous tree in the temporary directory for scoped cleanup.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    if rename(-100, os.fsencode(staged), -100, os.fsencode(dest), 2):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(dest))


def hash_json(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def response_hash(closure):
    with tarfile.open(closure) as archive:
        members = [entry for entry in archive.getmembers() if entry.isfile() and Path(entry.name).name == "response.txt"]
        need(len(members) == 1, "closure must contain exactly one response.txt")
        return hashlib.sha256(archive.extractfile(members[0]).read()).hexdigest()


def read(path):
    need(path.is_file(), f"missing prerequisite {path}")
    return json.loads(path.read_text())


def local_environment():
    blocked = {"LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT", "LD_DEBUG",
               "LLVM_PROFILE_FILE", "LLVM_PROFILE_VERBOSE"}
    return {**{key: value for key, value in os.environ.items() if key not in blocked}, "LC_ALL": "C"}


class Workflow:
    def __init__(self, options):
        self.options = options
        self.root = options.work_dir.resolve()
        self.src = self.root/"source"/f"ffmpeg-{VERSION}"
        self.order_dir = self.root/"orders"
        self.raw = self.root/"profiles/raw"
        self.merged = self.root/"profiles/merged"
        self.baseline = self.root/"results/baseline"
        self.candidate = self.root/"results/orderfile"
        self.logs = self.root/"logs"
        self.summary = self.root/"results/summary.json"
        self.active_generation = self.root/"active-generation.json"
        self.link_attempt = self.root/"results/link-attempt.json"
        self.state = self.root/"workspace.json"
        self.env = local_environment()
        self.config = read(self.state) if self.state.exists() else None

    def tool(self, name):
        return Path(self.config["llvm_dir"])/"bin"/name

    def profile(self, *args):
        return command([self.tool("llvm-profdata"), *args], env=self.env, capture=True)

    def prepare(self):
        need(platform.machine() == "x86_64" and sys.platform == "linux", "requires Linux x86_64")
        need(self.options.llvm_dir or self.config, "prepare requires --llvm-dir")
        need(not self.config, "prepare already completed; run the next explicit stage or use a new work dir")
        self.root.mkdir(parents=True, exist_ok=True)
        llvm = self.options.llvm_dir.resolve()
        versions, hashes = {}, {}
        for name in TOOLS:
            path = llvm/"bin"/name
            need(path.is_file() and os.access(path, os.X_OK), f"missing LLVM tool {path}")
            details = command([path, "--version"], env=self.env, capture=True)
            versions[name] = next((line.strip() for line in details.splitlines() if LLVM in line), details.splitlines()[0])
            need(re.search(rf"\b{re.escape(LLVM)}\b", versions[name]),
                 f"expected LLVM {LLVM} at {path}")
            hashes[name] = file_sha(path)
        clang = llvm/"bin/clang"
        target = command([clang, "--no-default-config", "-dumpmachine"], env=self.env, capture=True).strip()
        need(target.startswith("x86_64") and "-linux-" in target, f"requires native x86_64 Linux Clang, found {target}")
        runtime = Path(command([clang, "--no-default-config", "-print-file-name=libclang_rt.profile-x86_64.a"],
                               env=self.env, capture=True).strip())
        if not runtime.is_file():
            runtime = Path(command([clang, "--no-default-config", "-print-runtime-dir"],
                                   env=self.env, capture=True).strip())/"libclang_rt.profile.a"
        need(runtime.is_file(), "matching compiler-rt libclang_rt.profile is missing from the LLVM toolchain")
        help_text = command([llvm/"bin/ld.lld", "--help"], env=self.env, capture=True)
        need("--symbol-ordering-file" in help_text and "--reproduce" in help_text, "required LLD features missing")
        archive = self.options.source_tar
        if archive is None:
            archive = self.root/f"ffmpeg-{VERSION}.tar.xz"
            if not archive.exists():
                partial = archive.with_suffix(".part")
                command(["curl", "--fail", "--location", "--retry", "2", "-o", partial, SOURCE_URL], env=self.env)
                need(file_sha(partial) == SOURCE_SHA, "downloaded upstream source SHA256 differs")
                partial.replace(archive)
        need(file_sha(archive) == SOURCE_SHA, f"FFmpeg source SHA256 must be {SOURCE_SHA}")
        with TemporaryDirectory(dir=self.root, prefix=".source-") as work:
            extract(archive, Path(work))
            source = Path(work)/self.src.name
            need((source/"VERSION").read_text().strip() == VERSION, "not the expected FFmpeg release tarball")
            self.src.parent.mkdir(exist_ok=True)
            need(not self.src.exists(), f"source exists without workspace receipt: {self.src}")
            source.rename(self.src)
        rt_sha = file_sha(runtime)
        reference = read(HERE/"evidence/RUN_RECEIPT.json")["source_and_tools"]
        ref_check = {name: "MATCH" if hashes[name] == reference["llvm_tool_sha256"][name] else "DIFFERENT"
                     for name in TOOLS}
        ref_check["compiler_rt_profile_archive"] = "MATCH" if rt_sha == reference["compiler_rt_sha256"] else "DIFFERENT"
        self.config = {"version": VERSION, "source_url": SOURCE_URL, "source_sha256": SOURCE_SHA,
                       "reference_tool_hash_comparison": ref_check,
                       "llvm_dir": str(llvm), "llvm_versions": versions, "llvm_tool_sha256": hashes, "target": target,
                       "compiler_rt_sha256": rt_sha}
        write_json(self.state, self.config)
        print(f"Source ready {self.src}\nFFmpeg SHA256 {SOURCE_SHA}\nLLVM {LLVM} ({target})")
        print(f"Reference tool hashes {json.dumps(ref_check, sort_keys=True)}")

    def build_path(self, kind):
        return self.root/"build"/kind

    def build(self, kind):
        work = self.build_path(kind)
        need(not (work/"build.json").exists(), f"{kind} build already completed; run the next explicit stage")
        work.parent.mkdir(parents=True, exist_ok=True)
        if work.exists():
            previous = work.with_name(f".{kind}-incomplete-{uuid4().hex}")
            work.rename(previous)
            print(f"Preserved incomplete build {previous}")
        work.mkdir()
        # Training and Release share the exact compiler options, apart from profile instrumentation.
        cc = self.tool("clang")
        ldflags = f"--ld-path={self.tool('ld.lld')} -Wl,--build-id=sha1,--icf=none,--call-graph-profile-sort=none"
        configure = [self.src/"configure", "--disable-autodetect", "--disable-everything",
                     "--disable-static", "--enable-shared", "--disable-doc",
                     "--disable-ffplay", "--disable-ffprobe", "--disable-x86asm", "--disable-network",
                     "--enable-ffmpeg", "--enable-protocol=file", "--enable-indev=lavfi",
                     "--enable-demuxer=mpegvideo", "--enable-muxer=mpeg2video,rawvideo",
                     "--enable-decoder=mpeg2video,wrapped_avframe", "--enable-encoder=mpeg2video,rawvideo,wrapped_avframe",
                     "--enable-parser=mpegvideo", "--enable-filter=testsrc2,smptebars",
                     f"--cc={cc}", f"--ld={cc}", f"--ar={self.tool('llvm-ar')}", f"--nm={self.tool('llvm-nm')}",
                     f"--ranlib={self.tool('llvm-ranlib')}", "--optflags=-O2",
                     "--extra-cflags=--no-default-config -g -ffunction-sections -funique-internal-linkage-names",
                     f"--extra-ldflags=--no-default-config {ldflags}"]
        command(configure, cwd=work, env=self.env, log=self.logs/f"{kind}-configure.log")
        link_only = (f"-fprofile-generate -ftemporal-profile -Wl,-Map={work/'codec.map'}" if kind == "training"
                     else f"-Wl,--reproduce={work/'codec-repro.tar'}")
        compile_only = "libavcodec/%.o: private CFLAGS += -fprofile-generate -ftemporal-profile\n" if kind == "training" else ""
        extra = work/"orderfile.mk"
        extra.write_text(f"{compile_only}libavcodec/{CODEC}: private LD = {cc} {link_only}\n")
        command(["make", "-f", "Makefile", "-f", extra, f"-j{self.options.jobs}", "V=1", "ffmpeg"],
                cwd=work, env=self.env, log=self.logs/f"{kind}-make.log")
        codec = work/"libavcodec"/CODEC
        need(codec.is_file() and (work/"ffmpeg").is_file(), f"{kind} build missing ffmpeg or {CODEC}")
        elf = elf_summary(codec)
        need(elf["build_id"], f"{kind} codec missing build ID")
        evidence = work/("codec.map" if kind == "training" else "codec-repro.tar")
        need(evidence.is_file(), f"{kind} codec link evidence missing")
        if kind == "release":
            self.baseline.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=self.baseline.parent, prefix=".baseline-") as stage, self.replay(evidence) as root:
                folder = Path(stage)/"bundle"
                receipt = self.link(folder, root)
                need(receipt["elf_sha256"] == file_sha(codec), "baseline replay differs from the original Release build")
                write_json(folder/"link.json", receipt)
                publish_tree(folder, self.baseline)
        write_json(work/"build.json", {"kind": kind, "codec_sha256": file_sha(codec), "codec": elf,
                                       "link_evidence_sha256": file_sha(evidence)})
        print(f"{kind} build ready {work}\n{CODEC} Build ID {elf['build_id']}")

    @contextmanager
    def replay(self, closure):
        with TemporaryDirectory(dir=self.baseline.parent, prefix=".replay-") as scratch:
            dest = Path(scratch)
            extract(closure, dest)
            roots = [path.parent for path in dest.rglob("response.txt")]
            need(len(roots) == 1, "closure must contain exactly one response.txt")
            yield roots[0]

    def host_env(self, kind, override=None):
        work = self.build_path(kind)
        read(work/"build.json")
        paths = sorted(p for p in work.iterdir() if p.name.startswith("lib") and p.is_dir())
        if override:
            paths.insert(0, override)
        return {**self.env, "LD_LIBRARY_PATH": ":".join(map(str, paths))}

    def make_media(self):
        env = self.host_env("training")
        dest = self.root/"media"
        dest.mkdir(exist_ok=True)
        rows = {}
        with TemporaryDirectory(dir=self.root, prefix=".media-profile-") as scratch:
            env["LLVM_PROFILE_FILE"] = str(Path(scratch)/"%m-%b-%p.profraw")
            for name, (filter_name, width, height, frames) in VIDEO.items():
                output = dest/(name+".m2v")
                command([self.build_path("training")/"ffmpeg", "-v", "error", "-nostdin", "-y",
                         "-filter_threads", "1", "-f", "lavfi", "-i", f"{filter_name}=size={width}x{height}:rate=24",
                         "-frames:v", frames, "-pix_fmt", "yuv420p", "-c:v", "mpeg2video", "-threads", "1",
                         "-g", "6", "-q:v", "4", "-f", "mpeg2video", output], env=env, log=self.logs/f"media-{name}.log")
                rows[name] = {"width": width, "height": height, "frames": frames, "sha256": file_sha(output)}
        write_json(dest/"manifest.json", rows)
        print(f"Three MPEG-2 clips ready {dest}")

    def media(self):
        dest = self.root/"media"
        samples = read(dest/"manifest.json")
        for name, row in samples.items():
            need(file_sha(dest/(name+".m2v")) == row["sha256"], f"media changed: {name}")
        return samples

    def decode(self, kind, source, output, env, log):
        command([self.build_path(kind)/"ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1", "-f", "mpegvideo",
                 "-i", source, "-map", "0:v:0", "-pix_fmt", "yuv420p", "-c:v", "rawvideo", "-threads", "1",
                 "-f", "rawvideo", output], env=env, log=log)

    def collect(self):
        media = self.media()
        work = self.build_path("training")
        bid = read(work/"build.json")["codec"]["build_id"]
        need(not self.raw.exists(), f"raw runs already exist: {self.raw}; use a new work directory for a new collection")
        self.raw.parent.mkdir(exist_ok=True)
        rows = []
        # The whole raw directory appears only after all independent runs pass.
        with TemporaryDirectory(dir=self.raw.parent, prefix=".collect-") as workdir:
            scratch = Path(workdir)/"raw"
            scratch.mkdir()
            for index, name in enumerate(("training-a", "training-b"), 1):
                run = scratch/f"{index:02d}-{name}"
                run.mkdir()
                env = {**self.host_env("training"), "LLVM_PROFILE_FILE": str(run/"%m-%b-%p.profraw")}
                decoded = Path(workdir)/"decoded.yuv"
                self.decode("training", self.root/"media"/f"{name}.m2v", decoded, env, self.logs/f"collect-{name}.log")
                expected = media[name]
                need(decoded.stat().st_size == expected["frames"]*expected["width"]*expected["height"]*3//2,
                     f"wrong training frame count: {name}")
                candidates = []
                for artifact in sorted(run.glob("*.profraw")):
                    show = self.profile("show", "--binary-ids", artifact)
                    ids = re.findall(r"^[0-9a-f]{16,}$", show.split("Binary IDs:", 1)[-1].strip(), re.M)
                    need(len(ids) == 1, f"raw profile lacks a unique DSO Build ID: {artifact}")
                    group = scratch/"by-build-id"/ids[0]
                    group.mkdir(parents=True, exist_ok=True)
                    target = group/f"{run.name}-{artifact.name}"
                    artifact.rename(target)
                    row = {"run": index, "scenario": name, "media_sha256": expected["sha256"], "build_id": ids[0],
                           "path": target.relative_to(scratch).as_posix(), "sha256": file_sha(target)}
                    rows.append(row)
                    if ids[0] == bid:
                        _, traces = native_traces(self.profile("show", "--binary-ids", "--temporal-profile-traces", target))
                        need(len(traces) == 1, "one genuine Temporal trace required per training process")
                        row["trace_length"] = len(traces[0][1])
                        candidates.append(row)
                need(len(candidates) == 1, f"{name}: missing or repeated codec profile for {bid}")
                run.rmdir()
            write_json(scratch/"manifest.json", {"target_build_id": bid, "profiles": rows})
            scratch.rename(self.raw)
        print(f"{len(rows)} raw profile files grouped by Build ID under {self.raw}")

    def merge(self):
        raw = read(self.raw/"manifest.json")
        rows = [row for row in raw["profiles"] if row["build_id"] == raw["target_build_id"]]
        need([row["run"] for row in rows] == [1, 2], "codec raw trace run set is incomplete")
        self.merged.mkdir(parents=True, exist_ok=True)
        traces, paths = [], []
        for row in rows:
            path = self.raw/row["path"]
            need(file_sha(path) == row["sha256"], "raw profile changed")
            ids, trace = native_traces(self.profile("show", "--binary-ids", "--temporal-profile-traces", path))
            need(ids == [raw["target_build_id"]] and len(trace) == 1 and len(trace[0][1]) == row["trace_length"],
                 "raw trace identity or boundary changed")
            traces.extend(trace)
            paths.append(path)
        options = ["--num-threads=1", f"--temporal-profile-trace-reservoir-size={len(traces)}",
                   f"--temporal-profile-max-trace-length={max(len(names) for _, names in traces)}"]
        with TemporaryDirectory(dir=self.merged.parent, prefix=".merge-") as scratch:
            staged = Path(scratch)/"bundle"
            staged.mkdir()
            target = staged/"libavcodec.profdata"
            self.profile("merge", *options, *paths, "-o", target)
            ids, merged = native_traces(self.profile("show", "--binary-ids", "--temporal-profile-traces", target))
            need(ids == [raw["target_build_id"]] and traces == merged, "merge changed trace sequence or Build ID")
            write_json(staged/"manifest.json", {"build_id": ids[0], "sha256": file_sha(target), "inputs": rows,
                                                "options": options, "trace_lengths": [len(x[1]) for x in merged]})
            publish_tree(staged, self.merged)
        print(f"Merged {len(traces)} traces into {self.merged/'libavcodec.profdata'}")

    def input_evidence(self):
        profile = self.merged/"libavcodec.profdata"
        profile_path = self.merged/"manifest.json"
        merged = read(profile_path)
        need(file_sha(profile) == merged["sha256"], "merged profile SHA changed")
        release_path = self.build_path("release")/"build.json"
        release = read(release_path)
        closure = release_path.parent/"codec-repro.tar"
        need(file_sha(closure) == release["link_evidence_sha256"], "frozen Release closure changed")
        baseline_path = self.baseline/"link.json"
        baseline = read(baseline_path)
        need(file_sha(self.baseline/CODEC) == baseline["elf_sha256"] == release["codec_sha256"],
             "baseline ELF changed")
        need(file_sha(self.baseline/"link.map") == baseline["map_sha256"], "baseline Map changed")
        response = response_hash(closure)
        need(response == baseline["response_sha256"], "baseline response differs from closure")
        linker = file_sha(self.tool("ld.lld"))
        need(linker == baseline["linker_sha256"] == self.config["llvm_tool_sha256"]["ld.lld"], "LLD changed")
        return {
            "profile_sha256": merged["sha256"], "profile_manifest_sha256": file_sha(profile_path),
            "baseline_sha256": baseline["elf_sha256"], "baseline_map_sha256": baseline["map_sha256"],
            "baseline_link_receipt_sha256": file_sha(baseline_path),
            "release_build_receipt_sha256": file_sha(release_path), "closure_sha256": release["link_evidence_sha256"],
            "linker_sha256": linker, "response_sha256": response,
        }

    def generation_evidence(self):
        path = self.order_dir/"manifest.json"
        generated = read(path)
        active = read(self.active_generation)
        need(generated["strategy"] in ("llvm-bp", "google")
             and active == {key: generated[key] for key in ("generation_id", "strategy")},
             "no published order for the current Generation")
        if self.options.strategy is not None:
            need(self.options.strategy == generated["strategy"], "requested strategy differs from current Generation")
        values = {**self.input_evidence(), **active,
                  "native_sha256": file_sha(self.order_dir/"libavcodec.native.order"),
                  "order_sha256": file_sha(self.order_dir/"libavcodec.order"),
                  "identity_sha256": file_sha(self.order_dir/"identity.tsv")}
        for key, value in values.items():
            need(generated.get(key) == value, f"Generation evidence changed: {key}")
        return {**values, "generation_manifest_sha256": file_sha(path),
                "active_generation_sha256": file_sha(self.active_generation)}

    def generate(self):
        self.summary.unlink(missing_ok=True)
        active = {"generation_id": uuid4().hex, "strategy": self.options.strategy or "llvm-bp"}
        write_json(self.active_generation, active)
        inputs = self.input_evidence()
        with TemporaryDirectory(dir=self.root, prefix=".generate-") as scratch:
            report = self.generate_orders(Path(scratch)/"bundle", active, inputs)
        print(f"Native order {self.order_dir/'libavcodec.native.order'} ({report['native_count']} functions, SHA256 {report['native_sha256']})")
        print(f"LLD order {self.order_dir/'libavcodec.order'} ({report['release_count']} functions, SHA256 {report['order_sha256']})")
        print(f"Exact match {report['release_count']}/{report['native_count']} ({report['matched_pct']:.2f}%)")
        counts = report["exclusion_and_match_counts"]
        print("Exclusions " + json.dumps({k:v for k,v in counts.items() if k != "INCLUDED"}, sort_keys=True))

    def generate_orders(self, folder, active, inputs):
        merged = self.merged/"libavcodec.profdata"
        receipt = read(self.merged/"manifest.json")
        ids, traces = native_traces(self.profile("show", "--binary-ids", "--temporal-profile-traces", merged))
        need(ids == [receipt["build_id"]], "merged profile Build ID changed")
        folder.mkdir()
        native = folder/"libavcodec.native.order"
        if active["strategy"] == "llvm-bp":
            self.profile("order", merged, "-o", native)
            names = order_names(native.read_text())
        else:
            need(all(weight == 1 for weight, _ in traces), "Chromium Clustering requires unit trace weights")
            sys.path.insert(0, str(HERE.parent/"vendor/chromium"))
            from cluster import Clustering
            names = Clustering.ClusteredSymbolLists([rows for _, rows in traces], None)
            native.write_text("\n".join(names)+"\n")
        need(len(names) == len(set(names)) and set(names) == {n for _, trace in traces for n in trace},
             "native generator changed the complete Temporal identity set")
        training = self.build_path("training")
        training_elf = training/"libavcodec"/CODEC
        need(elf_summary(training_elf)["build_id"] == ids[0], "training ELF differs from profile provider")
        baseline = self.baseline/CODEC
        release = self.build_path("release")
        need(file_sha(training/"codec.map") == read(training/"build.json")["link_evidence_sha256"], "training Map changed")
        with self.replay(release/"codec-repro.tar") as root:
            need(file_sha(root/"response.txt") == inputs["response_sha256"], "Release response differs from baseline")
            ranked, rows = bind_order(names, self.src, training, release, training_elf, training/"codec.map",
                                      baseline, self.baseline/"link.map", replay_root=root)
        need(ranked, "no exact Training-to-Release bindings")
        dest = folder/"libavcodec.order"
        dest.write_text("\n".join(ranked)+"\n")
        with (folder/"identity.tsv").open("w", newline="") as log:
            writer = csv.writer(log, delimiter="\t", lineterminator="\n")
            writer.writerow(("profile_identity", "exact_symbol", "status", "tu"))
            writer.writerows(rows)
        counts = dict(sorted(Counter(row[2] for row in rows).items()))
        matched = counts["INCLUDED"]
        report = {**inputs, **active, "native_sha256": file_sha(native), "order_sha256": file_sha(dest),
                  "identity_sha256": file_sha(folder/"identity.tsv"),
                  "native_count": len(names), "release_count": len(ranked), "matched_pct": 100*matched/len(names),
                  "exclusion_and_match_counts": counts}
        write_json(folder/"manifest.json", report)
        need(self.input_evidence() == inputs, "input evidence changed while generating")
        publish_tree(folder, self.order_dir)
        return report

    def link(self, folder, root, order=None):
        folder.mkdir(parents=True, exist_ok=True)
        codec, link_map = folder/CODEC, folder/"link.map"
        flags = []
        used_order_sha = None
        if order:
            local_order = root/"libavcodec.order"
            need(not local_order.exists(), "captured Release input unexpectedly contains an Orderfile")
            local_order.write_bytes(order.read_bytes())
            used_order_sha = file_sha(local_order)
            flags.append(f"--symbol-ordering-file={local_order.name}")
        response = root/"response.txt"
        argv = [self.tool("ld.lld"), "@response.txt", "--no-demangle", "-o", codec, "-Map", link_map, *flags]
        command(argv, cwd=root, env=self.env, log=folder/"link.log")
        log = (folder/"link.log").read_text()
        need(not re.search(r"warning:.*(?:symbol ordering|symbol-ordering|duplicate ordered symbol)", log, re.I),
             f"LLD reported Orderfile problems; see {folder/'link.log'}")
        if not (folder/"libavcodec.so").exists():
            (folder/"libavcodec.so").symlink_to(CODEC)
        receipt = {"response_sha256": file_sha(response), "linker_sha256": self.config["llvm_tool_sha256"]["ld.lld"],
                   "elf_sha256": file_sha(codec), "map_sha256": file_sha(link_map), "order_sha256": used_order_sha,
                   "elf": elf_summary(codec)}
        return receipt

    def relink(self):
        self.summary.unlink(missing_ok=True)
        attempt = uuid4().hex
        write_json(self.link_attempt, {"attempt_id": attempt, "status": "STARTED"})
        generated = self.generation_evidence()
        order = self.order_dir/"libavcodec.order"
        closure = self.build_path("release")/"codec-repro.tar"
        with TemporaryDirectory(dir=self.candidate.parent, prefix=".candidate-") as work, self.replay(closure) as root:
            folder = Path(work)/"bundle"
            need(file_sha(root/"response.txt") == generated["response_sha256"], "candidate response differs from baseline")
            try:
                current = self.link(folder, root, order)
                self.publish_candidate(folder, current, generated, attempt)
            except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
                write_json(self.link_attempt, {"attempt_id": attempt, "status": "FAILED"})
                if (folder/"link.log").is_file():
                    self.logs.mkdir(parents=True, exist_ok=True)
                    log = self.logs/f"relink-failed-{attempt}.log"
                    shutil.copyfile(folder/"link.log", log)
                    raise ValueError(f"relink did not publish a candidate; see {log}: {exc}") from exc
                raise
        write_json(self.link_attempt, {"attempt_id": attempt, "status": "PUBLISHED"})
        comparison = read(self.candidate/"layout.json")
        print(f"Candidate {self.candidate/CODEC}\nBuild ID {current['elf']['build_id']}\n"
              f"Observed {comparison['candidate_ordered_functions']} placed ranks; linked ABI signatures equal")

    def publish_candidate(self, folder, current, generated, attempt):
        need(current["order_sha256"] == generated["order_sha256"], "Orderfile changed during link")
        comparison = self.check_layout(folder, current["elf_sha256"])
        write_json(folder/"layout.json", comparison)
        need(self.generation_evidence() == generated, "Generation changed during relink")
        write_json(folder/"link.json", {**current, "generation": generated, "attempt_id": attempt,
                                        "layout_sha256": file_sha(folder/"layout.json")})
        publish_tree(folder, self.candidate)

    def check_layout(self, folder, elf_sha):
        candidate = folder/CODEC
        need(file_sha(candidate) == elf_sha, "candidate ELF changed after link")
        baseline_abi = abi_signature(self.baseline/CODEC)
        need(baseline_abi == abi_signature(candidate), "dynamic ABI or DSO dependency signatures differ")
        report = layout_report((self.order_dir/"libavcodec.order").read_text().splitlines(),
                               self.baseline, folder, CODEC)
        return {**report, "abi_signature_sha256": hash_json(baseline_abi)}

    def candidate_evidence(self, generated):
        path = self.candidate/"link.json"
        record = read(path)
        attempt = read(self.link_attempt)
        need(attempt["status"] == "PUBLISHED" and record.get("generation") == generated
             and record.get("attempt_id") == attempt["attempt_id"],
             "candidate is from a historical Generation or link attempt; run relink")
        for key in ("order_sha256", "linker_sha256", "response_sha256"):
            need(record[key] == generated[key], f"candidate link {key} differs")
        need(file_sha(self.candidate/"link.map") == record["map_sha256"], "candidate Map changed")
        layout = self.candidate/"layout.json"
        need(file_sha(layout) == record["layout_sha256"], "candidate layout receipt changed")
        comparison = read(layout)
        need(comparison == self.check_layout(self.candidate, record["elf_sha256"])
             and comparison["orderfile"] == record["elf"],
             "candidate layout or ABI differs from the current ELF and Map")
        return comparison, {**generated, "candidate_sha256": record["elf_sha256"],
                            "candidate_map_sha256": record["map_sha256"],
                            "candidate_link_receipt_sha256": file_sha(path),
                            "layout_sha256": record["layout_sha256"], "abi_signature_sha256": comparison["abi_signature_sha256"],
                            "link_attempt_sha256": file_sha(self.link_attempt), "link_attempt_id": attempt["attempt_id"]}

    def verify(self):
        self.summary.unlink(missing_ok=True)
        generated = self.generation_evidence()
        comparison, evidence = self.candidate_evidence(generated)
        media_path = self.root/"media/manifest.json"
        media_hash = file_sha(media_path)
        clips = self.media()
        executable = self.build_path("release")/"ffmpeg"
        executable_hash = file_sha(executable)
        rows = {}
        for label, folder in (("baseline", self.baseline), ("orderfile", self.candidate)):
            receipt = read(folder/"link.json")
            codec = folder/CODEC
            need(file_sha(codec) == receipt["elf_sha256"], f"{label} ELF changed after link")
            env = {**self.host_env("release", folder), "LD_DEBUG": "libs"}
            results = {}
            for name, spec in clips.items():
                output = folder/f"{name}.yuv"
                log = folder/f"{name}.loader.log"
                self.decode("release", self.root/"media"/f"{name}.m2v", output, env, log)
                loaded = re.findall(r"calling init:\s+(\S+/libavcodec\.so\.62)\s*$", log.read_text(), re.M)
                need(len(loaded) == 1 and Path(loaded[0]).resolve() == codec.resolve(), f"{label}: codec load path did not match")
                bytes_expected = spec["frames"]*spec["width"]*spec["height"]*3//2
                need(output.stat().st_size == bytes_expected, f"{label}/{name}: unexpected decoded frame count")
                results[name] = {"frames": spec["frames"], "bytes": bytes_expected, "i420_sha256": file_sha(output)}
            write_json(folder/"oracle.json", {"codec": receipt["elf"], "loaded_codec_verified": True, "clips": results})
            rows[label] = results
        need(rows["baseline"] == rows["orderfile"], "candidate output differs from baseline")
        need(self.generation_evidence() == generated and file_sha(media_path) == media_hash and self.media() == clips
             and file_sha(executable) == executable_hash,
             "Generation or media changed during verification")
        need(self.candidate_evidence(generated) == (comparison, evidence), "candidate changed during verification")
        write_json(self.summary, {"status": "PASS", "strategy": generated["strategy"],
                                  "evidence": {**evidence, "media_manifest_sha256": media_hash,
                                               "release_ffmpeg_sha256": executable_hash,
                                               "baseline_oracle_sha256": file_sha(self.baseline/"oracle.json"),
                                               "candidate_oracle_sha256": file_sha(self.candidate/"oracle.json")},
                                  "oracle": rows["baseline"], "layout": comparison, "runtime_performance": "NOT_MEASURED"})
        print(f"PASS: both loaded DSOs verified; {sum(row['frames'] for row in rows['baseline'].values())} I420 frames byte-identical")
        print(f"Summary {self.root/'results/summary.json'}")

    def run(self, phase):
        if phase != "prepare":
            need(self.config is not None, "run prepare first")
        if phase.startswith("build-"):
            self.build(phase.removeprefix("build-"))
        else:
            getattr(self, phase.replace("-", "_"))()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=(*STAGES, "run"))
    cli.add_argument("--work-dir", type=Path, required=True)
    cli.add_argument("--llvm-dir", type=Path, help="LLVM 22.1.8 install root (required for first prepare)")
    cli.add_argument("--source-tar", type=Path, help="optional verified upstream FFmpeg archive")
    cli.add_argument("--jobs", type=int, default=6)
    cli.add_argument("--strategy", choices=("llvm-bp", "google"),
                     help="default llvm-bp for generation; otherwise verify the selected strategy when given")
    args = cli.parse_args()
    try:
        need(args.jobs > 0, "--jobs must be positive")
        for path in (args.work_dir, args.llvm_dir):
            if path:
                need(re.fullmatch(r"[/A-Za-z0-9_.+\-]+", str(path.resolve())),
                     "work and LLVM paths must use portable ASCII filename characters")
        plan = Workflow(args)
        plan.root.mkdir(parents=True, exist_ok=True)
        with (plan.root/".workflow.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            plan.config = read(plan.state) if plan.state.exists() else None
            for stage in STAGES if args.stage == "run" else (args.stage,):
                plan.run(stage)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        cli.exit(1, f"ERROR: {exc}\n")


if __name__ == "__main__":
    main()
