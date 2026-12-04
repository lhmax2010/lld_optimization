"""Bind Temporal traces to retained capture records and native merge order."""
from pathlib import Path

from provenance import artifact, command, descriptor, digest, need, read, sha
from temporal import traces_from_show

COLLECTION = "generic-temporal-collection-v1"
OBSERVATION = "generic-temporal-process-observation-v1"
INDEX = "generic-temporal-index-v1"
DIRECT = "COLLECTOR_OBSERVED"
EXTERNAL = "EXTERNAL_DECLARED"
FIELDS = ("collection_id", "run_id", "process_instance", "scenario", "build_id",
          "raw_profile_sha256", "raw_trace_index", "trace_sequence_sha256", "weight")


def observe_profile(tool, raw, build_id):
    ids, traces = traces_from_show(command([tool, "show", "--binary-ids", "--temporal-profile-traces", raw]).stdout)
    need(ids == [build_id], "Profile Build ID does not match the training DSO")
    need(len(traces) == 1, "raw profile requires one actual trace")
    return traces[0]


def record(tool, raw, build_id, collection_id, run_id, process_instance, scenario):
    weight, names = observe_profile(tool, raw, build_id)
    return {"collection_id": collection_id, "run_id": run_id, "process_instance": process_instance,
            "scenario": scenario, "build_id": build_id, "raw_profile_sha256": sha(raw), "raw": descriptor(raw),
            "raw_trace_index": 0, "trace_sequence_sha256": digest(names), "weight": weight}


def process_start(pid):
    # comm may contain spaces and parentheses. Field 22 is the nineteenth field after comm.
    tail = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    ticks = int(tail[19])
    need(ticks > 0, "kernel process start ticks are unavailable")
    return ticks


def index_map(collection, indexed, records):
    return {"schema": INDEX, "collection_sha256": sha(collection), "indexed_sha256": sha(indexed),
            "traces": [{**{key: row[key] for key in FIELDS}, "trace_index": index}
                       for index, row in enumerate(records)]}


class ProfileInputs:
    def __init__(self, root, data, build_id):
        self.encoding = data["format"]
        expected_fields = {"format", "collection"}
        if self.encoding == "profdata":
            expected_fields |= {"indexed", "index"}
        need(self.encoding in ("profraw", "profdata") and data.keys() == expected_fields,
             "profile uses a collection receipt and, for profdata, an indexed trace receipt")
        self.collection, self.indexed, self.index = artifact(root, data["collection"]), None, None
        receipt = read(self.collection)
        self.source = receipt["source"]
        need(receipt["schema"] == COLLECTION and self.source in (DIRECT, EXTERNAL), "unknown collection provenance")
        need(receipt["records"] and receipt["build_id"] == build_id, "Profile Build ID collection mismatch")
        self.build_id = build_id
        self.records, self.files = [], {"collection": self.collection}
        used = {"run": set(), "process": set(), "raw": set(), "observation": set()}
        raw_shas = set()
        for i, row in enumerate(receipt["records"]):
            need(all(isinstance(row[key], str) and row[key] for key in (
                "collection_id", "run_id", "process_instance", "scenario")), "missing collection identity")
            need(row["collection_id"] == receipt["collection_id"] and row["build_id"] == build_id
                 and row["raw_trace_index"] == 0, "collection record Build ID or trace index changed")
            raw = artifact(self.collection.parent, row["raw"]).resolve()
            need(raw.suffix == ".profraw" and row["raw_profile_sha256"] == row["raw"]["sha256"],
                 "raw capture hash or format changed")
            for key, value in (("run", row["run_id"]), ("process", row["process_instance"]), ("raw", raw)):
                need(value not in used[key], f"duplicate acquisition {key}")
                used[key].add(value)
            if self.source == DIRECT:
                proof = artifact(self.collection.parent, row["observation"])
                observation = read(proof)
                need(set(observation) == {"schema", "record", "pid", "start_ticks", "raw_name"} and
                     observation["schema"] == OBSERVATION and observation["record"] == {key: row[key] for key in FIELDS}
                     and type(observation["pid"]) is int and observation["pid"] > 0
                     and type(observation["start_ticks"]) is int and observation["start_ticks"] > 0
                     and row["process_instance"] == f"{observation['pid']}:{observation['start_ticks']}"
                     and observation["raw_name"] == raw.name and raw.name.endswith(f"-{observation['pid']}.profraw")
                     and row["observation"]["sha256"] not in used["observation"],
                     "collector observation disagrees with acquisition record")
                used["observation"].add(row["observation"]["sha256"])
                self.files[f"observation:{i}"] = proof
            else:
                need(row["raw_profile_sha256"] not in raw_shas,
                     "duplicate raw bytes lack distinct collector observations")
                need(row["origin_evidence"], "external source requires a retained evidence reference")
                for j, entry in enumerate(row["origin_evidence"]):
                    self.files[f"external:{i}:{j}"] = artifact(self.collection.parent, entry)
            raw_shas.add(row["raw_profile_sha256"])
            self.records.append((raw, row))
            self.files[f"raw:{i}"] = raw
        if self.encoding == "profdata":
            self.indexed = artifact(root, data["indexed"])
            self.index = artifact(root, data["index"])
            need(self.indexed.suffix == ".profdata" and read(self.index) == index_map(
                self.collection, self.indexed, [row for _, row in self.records]),
                "indexed trace-to-acquisition mapping differs from the locked collection order")
            self.files.update(indexed=self.indexed, index=self.index)

    def native(self, tool, scratch):
        paths, observed = [], []
        for raw, row in self.records:
            weight, names = observe_profile(tool, raw, self.build_id)
            need(row["weight"] == weight and row["trace_sequence_sha256"] == digest(names),
                 "raw trace differs from capture observation")
            observed.append((weight, names))
            paths.append(raw)
        merged = scratch/"merged.profdata"
        options = ["--num-threads=1", f"--temporal-profile-trace-reservoir-size={len(observed)}",
                   f"--temporal-profile-max-trace-length={max(len(seq) for _, seq in observed)}"]
        command([tool, "merge", *options, *paths, "-o", merged])
        need(traces_from_show(command([tool, "show", "--binary-ids", "--temporal-profile-traces", merged]).stdout)
             == ([self.build_id], observed), "native merge changed process boundaries, weights, order or Build ID")
        if self.indexed:
            need(sha(self.indexed) == sha(merged), "indexed bytes differ from native merge of the locked acquisitions")
        return self.indexed or merged, observed, {"format": self.encoding, "source": self.source,
                "traces": [{**{key: row[key] for key in FIELDS}, "trace_index": index, "length": len(names)}
                           for index, ((_, row), (_, names)) in enumerate(zip(self.records, observed, strict=True))],
                "merge_options": options, "profile_sha256": sha(merged), "trace_sequence_sha256": digest(observed)}
