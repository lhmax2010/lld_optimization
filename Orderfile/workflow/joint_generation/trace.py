"""Import M6 first-hit records without conflating PC, file offset or function entry."""
from bisect import bisect_right
from collections import Counter, defaultdict
import json
import re

from shared import DSOS, FIXTURE, M6_COMMIT, artifact, build_id, require, token

SCHEMA = "joint-trace-v1"
ENTRY = "ENTRY_FIRST_OBSERVED_RETURN_PC"
TEMPORAL = "LLVM_TEMPORAL_FIRST_OBSERVED"


class Executable:
    def __init__(self, parser, image):
        self.parser = parser
        self.text = parser.inspect_elf(image["elf"], image["symbols"])
        require(self.text.build_id == image["build_id"], "training ELF Build ID mismatch")
        self.functions = [f for f in self.text.functions if f.size]
        self.addresses = [f.address for f in self.functions]
        self.ends = []
        for f in self.functions:
            self.ends.append(max(self.ends[-1] if self.ends else 0, f.address + f.size))

    def entry_event(self, seq, return_pc):
        """Return the byte before LR as a containment probe, not decoded BL/BLX."""
        require(type(seq) is int and seq >= 0 and type(return_pc) is int and return_pc > 0, "invalid Entry event")
        callsite = (return_pc & ~1 if self.text.thumb else return_pc) - 1
        index = bisect_right(self.addresses, callsite) - 1
        ranges = defaultdict(set)
        while index >= 0 and self.ends[index] > callsite:
            f = self.functions[index]
            if f.address <= callsite < f.address + f.size:
                ranges[f.address, f.size].add(f.name)
            index -= 1
        covering = [{"entry_va": first, "size": size, "aliases": sorted(names), "tu": "NOT_RECORDED"}
                    for (first, size), names in sorted(ranges.items())]
        try:
            files = self.parser.file_spans(self.text, [(callsite, callsite + 1)])
        except ValueError:
            files = []
        offset = files[0][0] if len(files) == 1 and files[0][1] - files[0][0] == 1 else "UNKNOWN"
        anomalies = sorted({name for row in covering for name in row["aliases"] if name.startswith("llvm.")})
        return {"seq": seq, "return_pc_elf": return_pc, "callsite_probe_va": callsite, "file_offset": offset,
                "thread": "NOT_RECORDED", "candidates": covering, "llvm_endpoints": anomalies,
                "mapping_evidence": "EXEC_PT_LOAD_AND_COVERING_SIZED_SYMBOLS",
                "address_status": ("UNMAPPED_FILE_OFFSET" if offset == "UNKNOWN" else "AMBIGUOUS_CONTAINMENT"
                                   if len(covering) > 1 else "EXACT_EXTENT" if covering else "UNRESOLVED_CONTAINMENT")}


def trace_header(run, family, dso, provider, origin, semantic):
    for field in ("scenario", "run", "process", "thread", "phase"):
        token(run.get(field, "NOT_RECORDED"))
    weight = run.get("weight", "NOT_RECORDED")
    require((type(weight) is int and weight > 0) or weight in ("UNKNOWN", "NOT_RECORDED"), "invalid trace weight")
    return {"schema": SCHEMA, "trace_id": f"{token(run['id'])}:{dso}", "collector": origin,
            "semantic_type": semantic, "training_config": family, "scenario": run.get("scenario", "NOT_RECORDED"),
            "run": run.get("run", "NOT_RECORDED"), "process": run.get("process", "NOT_RECORDED"),
            "thread": run.get("thread", "NOT_RECORDED"), "phase": run.get("phase", "NOT_RECORDED"),
            "thread_provenance": run.get("thread_provenance", "NOT_RECORDED"),
            "dso": dso, "build_id": provider["build_id"], "weight": weight,
            "weight_provenance": run.get("weight_provenance", "NOT_RECORDED"),
            "classification": run["classification"]}


def entry_traces(parser, images, runs, base, family, classification):
    executables = {name: Executable(parser, provider) for name, provider in images.items()}
    by_id = {image["build_id"]: dso for dso, image in images.items()}
    out, used_runs, used_files = [], set(), set()
    for run in runs:
        require(run["classification"] == classification and run["id"] not in used_runs, "run provenance or identity mismatch")
        used_runs.add(run["id"])
        raw = artifact(base, run["input"])
        require(raw not in used_files, "source file reused across process runs")
        used_files.add(raw)
        if run["format"] == "JOINT_TRACE_JSONL":
            require(classification == FIXTURE, "REAL requires fixed raw Entry TSV; JSONL is a cross-check")
            out.extend(import_entry_jsonl(raw, run, family, images, executables))
            continue
        require(run["format"] == "M6_ENTRY_TSV", "unsupported Entry input format")
        captured = parser.entry_trace(raw)
        if classification != FIXTURE:
            require(captured["version"] == 2 and captured["late"] == 0 and
                    len(captured["records"]) == run["expected_records"], "REAL Entry footer or record count drift")
        sent = {build_id(identity) for identity in run.get("non_target_build_ids", [])}
        require(not sent.intersection(by_id), "target provider declared as non-target")
        events, outside = defaultdict(list), Counter()
        for seq, (identity, pc) in enumerate(captured["records"]):
            if identity not in by_id:
                require(identity in sent, f"{run['id']}: undeclared non-target provider Build ID")
                outside[identity] += 1
                continue
            dso = by_id[identity]
            events[dso].append(executables[dso].entry_event(seq, pc))
        if classification != FIXTURE:
            require(set(outside) == sent, "REAL Entry provider is missing")
        for dso in DSOS:
            require(events[dso], f"{run['id']}/{dso}: no captured Entry observations")
            row = trace_header(run, family, dso, images[dso], "M6_ENTRY", ENTRY)
            out.append({**row, "load_bias": captured["load_bias"].get(row["build_id"], "NOT_RECORDED"),
                        "completeness": {"state": "COMPLETE_AT_SEAL", "dropped": 0, "unresolved": 0,
                                         "late": captured["late"] if captured["late"] is not None else "NOT_RECORDED"},
                        "provenance": {"input_sha256": run["input"]["sha256"], "m6_commit": M6_COMMIT,
                                       "source_format": f"M6_ENTRY_V{captured['version']}",
                                       "non_target_observations_by_build_id": dict(outside),
                                       "asset_member": run.get("asset_member", "NOT_RECORDED")},
                        "events": events[dso]})
    require(out, "Entry process runs have not been provided")
    return out


def import_entry_jsonl(raw, run, family, images, executables):
    """Revalidate shared rows against local frozen training ELFs, not supplied names alone."""
    rows = [json.loads(line) for line in raw.read_text().splitlines() if line.strip()]
    require(len(rows) == len(DSOS) and {row["dso"] for row in rows} == set(DSOS),
            "one JSONL row per DSO in an Entry process file")
    result, seqs = [], set()
    for row in rows:
        dso = row["dso"]
        expected = trace_header(run, family, dso, images[dso], "M6_ENTRY", ENTRY)
        require(all(row.get(key) == value for key, value in expected.items()), "shared trace/manifest fields disagree")
        complete = row["completeness"]
        require(complete["state"] == "COMPLETE_AT_SEAL" and complete["dropped"] == complete["unresolved"] == 0,
                "incomplete shared Entry trace")
        provenance = row["provenance"]
        require(provenance.get("m6_commit") == M6_COMMIT and
                re.fullmatch(r"[0-9a-f]{64}", provenance.get("input_sha256", "")), "unbound shared raw trace")
        events = []
        for item in row["events"]:
            event = executables[dso].entry_event(item["seq"], item["return_pc_elf"])
            require(item["seq"] not in seqs and (not events or events[-1]["seq"] < item["seq"]),
                    "global sequence is duplicated or moves backwards")
            require(all(item[k] == event[k] for k in ("candidates", "file_offset", "callsite_probe_va")),
                    "shared event identity or file offset differs from frozen ELF")
            if item.get("thread", "NOT_RECORDED") != "NOT_RECORDED":
                require(item.get("thread_provenance") not in (None, "UNKNOWN", "NOT_RECORDED"),
                        "shared event TID lacks provenance")
                event["thread"] = token(item["thread"])
                event["thread_provenance"] = item["thread_provenance"]
            seqs.add(item["seq"])
            events.append(event)
        require(events, "empty shared Entry provider")
        result.append({**expected, "load_bias": row.get("load_bias", "NOT_RECORDED"), "completeness": complete,
                       "provenance": {**provenance, "shared_jsonl_sha256": run["input"]["sha256"]}, "events": events})
    return result
