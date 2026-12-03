#!/usr/bin/env python3
"""Run the frozen four-way generator experiment against the original FFmpeg Release objects."""
import argparse
from collections import defaultdict
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import time

from workflow import ELF, PHASE3, ROOT, check, load, save, sha

sys.path.insert(0, str(PHASE3 / "h1_real"))
from run_h1 import context, check_inputs
from audit_h1 import abi_extra, load_layout, summarize_size
from verify_qemu import oracle, codec_path, UTIL_SHA
from audit_rank_names import original_objects
from simulate import Fixture, Placement, read_tsv, write_tsv

LANES = ("T-llvm-bp", "T-chromium", "C-llvm-bp", "C-chromium")
STUDY = PHASE3 / "evidence/3.3b"


def bind_rank_names(inputs, baseline, labels, names):
    """Associate exact input symbol plus section offset to the final STT_FUNC."""
    definitions = defaultdict(list)
    final = defaultdict(list)
    for symbol in baseline.symbols(wanted=names):
        if symbol.type == 2 and 0 < symbol.section < len(baseline.sections):
            final[symbol.name].append((baseline.code_address(symbol), symbol.size))
    for token, (path, identity) in inputs.items():
        check(sha(path) == identity, "retained ET_REL hash mismatch")
        obj = ELF(path)
        for symbol in obj.symbols(wanted=names) or []:
            if symbol.type == 2 and 0 < symbol.section < len(obj.sections):
                section = obj.sections[symbol.section]
                label = f"{token}:({section.name})"
                if label in labels and symbol.size > 0:
                    row = labels[label]
                    off = obj.code_address(symbol)
                    if off + symbol.size <= row.size and final[symbol.name] == [(row.address + off, symbol.size)]:
                        definitions[symbol.name].append((label, off, symbol.size))
        obj.data.close()
    check(set(definitions) == names and all(len(v) == 1 for v in definitions.values()),
          "incomplete exact ET_REL / E1 identity binding")
    out = {k: v[0] for k, v in definitions.items()}
    check(len({v[0] for v in out.values()}) == len(names), "two candidate ranks share one input section")
    return out


def once(config, files, outputs, prior, order, work):
    check_inputs(files)
    check(all(not p.exists() and not p.is_symlink() for p in outputs), "existing scratch output")
    work.mkdir()
    argv = [*prior, f"--symbol-ordering-file={order}"]
    save(work / "ld.argv.json", argv)
    budget = config["limits"]
    command = ["/usr/bin/taskset", "-c", str(config["cpu"]), "/usr/bin/time", "-f", "%M", "-o", str(work/"rss.txt"),
               "/usr/bin/timeout", "--kill-after=2s", str(budget["wall_seconds_per_link"]), *config["tool_wrapper"], *argv]
    save(work / "command.json", {"cwd": config["cwd"], "argv": command})

    def limit():
        cap = budget["vsize_limit_kib"] * 1024
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))

    start = time.monotonic()
    with (work / "stdout.txt").open("wb") as stdout, (work / "stderr.txt").open("wb") as stderr:
        result = subprocess.run(command, cwd=config["cwd"], stdout=stdout, stderr=stderr, preexec_fn=limit,
                                env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    wall_ms = (time.monotonic() - start)*1000
    for original in outputs:
        if original.is_file():
            original.rename(work/original.name)
    check(result.returncode == 0 and not (work / "stderr.txt").stat().st_size, "release link or warning, see retained logs")
    rss = int((work / "rss.txt").read_text())
    check(rss <= budget["peak_rss_kib_per_link"], "release link exceeded RSS budget")
    hashes = {k: sha(work/k) for k in ("result.elf", "layout.map", "link.d", "stdout.txt", "stderr.txt", "ld.argv.json")}
    save(work / "receipt.json", {"status": "PASS", "hashes": hashes, "wall_ms": wall_ms, "rss_kib": rss})
    return hashes


def audit(retained, fixture, group, folder, original_rows, bindings, order, baseline, all_inputs):
    import audit_arm as arm
    import audit_pair as prior

    target, rows, text = load_layout(folder)
    elf, sections, _ = target
    by_label = {r.input: r for r in rows}
    check(len(rows) == len(by_label) == 4564 and {(r.input,r.size,r.alignment) for r in rows} ==
          {(r.input,r.size,r.alignment) for r in original_rows}, "release input sections changed")
    names = order.read_text().splitlines()
    check([r.input for r in rows[:len(names)]] == [bindings[name][0] for name in names],
          "actual section prefix is different from the generated order")
    symbols = defaultdict(list)
    for sym in elf.symbols(wanted=set(names)):
        if sym.type == 2 and 0 < sym.section < len(elf.sections):
            symbols[sym.name].append((elf.code_address(sym), sym.size))
    check(all(symbols[n] == [(by_label[label].address + offset, size)]
              for n, (label, offset, size) in bindings.items()), "actual final identity mismatch")
    addr = tuple(by_label[r.input].address for r in original_rows)
    tail = next(r for r in sections.values() if r.output == ".text" and r.input == "<internal>:(.text.thunk)")
    pad = text.size - sum(r.size for r in rows) - tail.size
    check(len(elf.exec_segments) == 1 and pad >= 0, "unsupported actual segment placement")
    fixture.meta[group] = {"exec_segment": elf.exec_segments[0]}
    metrics = fixture.metrics(Placement(addr, pad, tail.address, text.size), group)
    analysis = folder / "arm"
    analysis.mkdir()
    prior.AUDIT = arm.AUDIT = analysis
    (analysis / group).mkdir()
    prior.read_run = arm.read_run = lambda _: folder
    thunk_symbols = [(s.name, elf.code_address(s), s.size, bool(s.value & 1))
                     for s in elf.symbols() if s.type == 2 and tail.address <= elf.code_address(s) < tail.address+tail.size]
    check(sum(s[2] for s in thunk_symbols) == tail.size, "unaccounted synthetic bytes")
    write_tsv(analysis / group / "thunks.tsv", [("name","address","size","thumb"), *thunk_symbols])
    branches = arm.branch_receipts(group, target, all_inputs)
    unwind, per_section = arm.unwind_rows(target)
    old_unwind, old_abi = baseline
    check(per_section == old_unwind and branches["known_range_only_thunks"] == 0, "ARM unwind or range thunk regression")
    contract = {**prior.abi(group), **abi_extra(folder / "result.elf")}
    check(contract == old_abi, "ABI contract differs from frozen R-A1")
    size = summarize_size(target, text, branches, unwind, folder)

    # Rebind only moved output paths so Validator can match the artifact in the archive.
    argv = load(folder / "ld.argv.json")
    rebound = argv.copy()
    rebound[argv.index("-o")+1] = str(folder/"result.elf")
    rebound[next(i for i,a in enumerate(argv) if a.startswith("--Map="))] = f"--Map={folder/'layout.map'}"
    save(folder/"validator-argv.json", rebound)
    platform = load(retained/"g0/experiment.json")
    files = {"elf": folder/"result.elf", "orderfile": order, "map": folder/"layout.map",
             "argv": folder/"validator-argv.json", "link_log": folder/"stderr.txt",
             "linker": Path(platform["tool_wrapper"][-1]), "linker_version": retained/"g0/lld.version.txt"}
    manifest = {"schema":1, "link_id": group, "target":{"machine":40, "build_id":elf.build_id},
                "argv_cwd":platform["cwd"], "linker_profile":{"id":"tizen-llvm-22.1.8-de305f2"},
                "inputs":{k:{"path":str(p), "sha256":sha(p)} for k,p in files.items()}}
    save(folder/"validator-manifest.json", manifest)
    subprocess.run([sys.executable, "-B", str(ROOT/"workflow.py"), "validate",
                    "--manifest", str(folder/"validator-manifest.json"), "--out", str(folder/"validator")],
                   check=True, timeout=60)
    proof=load(folder/"validator/report.json")
    result={"metrics":metrics, "size":size, "ABI_equal":True, "unwind_equal_sections":len(per_section),
            "interworking_sites":branches["sites"], "range_only_thunks":branches["known_range_only_thunks"],
            "exact_ordered_sections":len(names), "validator_report_sha256":sha(folder/"validator/report.json"),
            "validator_summary":proof["summary"], "order_sha256":sha(order)}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("retained", "baseline", "matrix", "work", "training", "held-out", "harness"):
        p.add_argument("--"+name, type=Path, required=True)
    a=p.parse_args()
    retained, e1, matrix, work, training, held, harness = (
        path.resolve() for path in (a.retained,a.baseline,a.matrix,a.work,a.training,a.held_out,a.harness))
    sys.path.insert(0,str(retained))
    import audit_pair as prior
    import audit_arm as arm

    cfg, files, e1argv, pos, _, outputs = context(retained, e1)
    frozen = retained/"links/R-A1/r1"
    a1argv = load(frozen/"ld.argv.json")
    check(a1argv == load(retained/"g0/R-A1.argv.json") and "--call-graph-profile-sort=none" in a1argv,
          "missing frozen CDSort=none release input")
    control = e1argv.copy()
    del control[pos]
    control[control.index("--call-graph-profile-sort=cdsort")] = "--call-graph-profile-sort=none"
    check(control == a1argv, "E1 and A1 controls differ")
    old_hashes = load(PHASE3/"evidence/3.2b2b/repeatability.json")["R-A1"][0]["hashes"]
    check(all(sha(frozen/k)==v for k,v in old_hashes.items()), "R-A1 artifact changed")
    orders={group:matrix/f"{group}.order" for group in LANES}
    identity=load(matrix/"identity.json")
    reference, original_rows, _ = load_layout(e1/"r1")
    names=set(identity["common_names"])
    check(sha(e1/"r1/result.elf") == identity["release_sha256"], "mismatched projected reference DSO")
    staged={}
    for group, order in orders.items():
        entries=order.read_text().splitlines()
        receipt=load(order.with_suffix(".receipt.json"))
        check(len(entries)==len(names) and set(entries)==names, f"bad projected rank set {group}")
        check(sha(order)==receipt["orderfile_sha256"]
              and sha(matrix/f"{group[0]}.json")==receipt["trace_sha256"], f"bad input/algorithm receipt {group}")
        staged[group]=receipt
    work.mkdir()
    save(work/"release-g0.json", {"status":"PASS","budget":8,"input_lock_sha256":sha(retained/"g0/link-input-lock.json"),
         "study_g0_sha256":sha(ROOT/"evidence/g0.json"),"common_exact":len(names),"variants":staged,
         "control_argv_count":len(a1argv), "same_cdsort":"none", "added_argv":["--symbol-ordering-file"]})

    inputs=original_objects(retained)
    labels={r.input:r for r in original_rows}
    bindings=bind_rank_names(inputs,reference[0],labels,names)
    all_inputs={label:path for label,(path,_) in inputs.items()}
    base,_,_=load_layout(frozen)
    _,old_unwind=arm.unwind_rows(base)
    prior.AUDIT=work
    (work/"R-A1").mkdir()
    prior.read_run=lambda _: frozen
    old_abi={**prior.abi("R-A1"),**abi_extra(frozen/"result.elf")}
    fixture=Fixture(STUDY)
    util=Path(cfg["cwd"])/"libavutil/libavutil.so.60"
    check(sha(util)==UTIL_SHA, "QEMU libavutil differs from frozen release")
    old_deps=set(load(frozen/"dependency-paths.json"))
    results={}
    for group, order in orders.items():
        lane=work/group
        lane.mkdir()
        first=lane/"r1"
        previous=None
        repeats=[]
        for i in (1,2):
            run=lane/f"r{i}"
            hashes=once(cfg, files, outputs, a1argv, order, run)
            check((run/"stdout.txt").read_bytes()==(frozen/"ld.stdout.txt").read_bytes(), "link trace differs")
            line=(run/"link.d").read_text().replace("\\\n"," ").splitlines()[0]
            deps={str((Path(cfg["cwd"])/v).resolve()) for v in line.split(":",1)[1].split()}
            check(deps == old_deps | {str(order)}, "non-orderfile link dependency changed")
            check(previous is None or previous==hashes,"non-reproducible release links")
            previous=hashes
            repeats.append(load(run/"receipt.json"))
            if i==1:
                info=audit(retained,fixture,group,first,original_rows,bindings,order,(old_unwind,old_abi),all_inputs)
                candidate=codec_path(lane,group,first/"result.elf")
                oracle(Path(cfg["sysroot"]),util,harness,training,held,candidate,lane)
                oracle_tsv=lane/"oracle-frames.tsv"
                oracle_tsv.write_text(oracle_tsv.read_text().replace("R-H1_sha256","actual_sha256",1))
                info["oracle"]=load(lane/"qemu-oracle.json")
        info.update(repeats=repeats, link_ms_median=statistics.median(x["wall_ms"] for x in repeats),
                    peak_rss_kib=max(x["rss_kib"] for x in repeats))
        results[group]=info
        save(work/"results.json",results)
        print(f"{group}: exact prefix {len(names)}, ELF/Map repeat PASS, ABI/unwind PASS, 142 I420 frames",flush=True)


if __name__ == "__main__":
    main()
