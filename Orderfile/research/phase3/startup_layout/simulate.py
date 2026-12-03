#!/usr/bin/env python3
"""Deterministic ARMv7l .text packing and boundary-aware residual layout simulation."""

import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

GROUPS = ("R-A1", "R-A2", "R-E0", "R-E1")
CLASSES = ("all", "O-O", "O-R/R-O", "R-R", "O-R", "R-O")
DISTANCES = ("start", "midpoint", "both_centers")
PAGE_SIZES = (4096, 65536)
CASE_NAMES = ("startup", "all_explicit", "hot80", "all_graph")


def read_tsv(path):
    with path.open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def write_tsv(path, rows):
    with path.open("w", newline="") as stream:
        csv.writer(stream, delimiter="\t", lineterminator="\n").writerows(rows)


def read_json(path):
    return json.loads(path.read_text())


def digest(data):
    return sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def align_up(value, alignment):
    return (value + alignment - 1) & -alignment


def distances(caller, callee, caller_size, callee_size):
    """The third distance is doubled so half-byte results remain exact."""
    return (
        abs(caller - callee),
        abs(caller + (caller_size + 1) // 2 - callee),
        abs(2 * (caller - callee) + caller_size - callee_size),
        max(0, callee - caller - caller_size, caller - callee - callee_size),
    )


def footprint(intervals, page_size):
    pages = set()
    for low, high in intervals:
        if low < high:
            pages.update(range(low // page_size, (high - 1) // page_size + 1))
    return len(pages)


def interval_bytes(intervals):
    total = 0
    end = 0
    for low, high in sorted(intervals):
        total += max(0, high - max(low, end))
        end = max(end, high)
    return total


@dataclass(frozen=True)
class Section:
    size: int
    alignment: int
    entry_candidate: bool


@dataclass(frozen=True)
class Edge:
    caller: int
    callee: int
    weight: int
    direction: str

    @property
    def category(self):
        return "O-R/R-O" if self.direction in ("O-R", "R-O") else self.direction


@dataclass(frozen=True)
class Placement:
    addresses: tuple
    padding: int
    synthetic_address: int
    text_size: int


def pack(sections, order, base, tail):
    cursor = base
    padding = 0
    addresses = [0] * len(sections)
    for i in order:
        section = sections[i]
        address = align_up(cursor, section.alignment)
        padding += address - cursor
        addresses[i] = address
        cursor = address + section.size
    synthetic = align_up(cursor, tail["alignment"])
    return Placement(tuple(addresses), padding + synthetic - cursor, synthetic, synthetic + tail["size"] - base)


def checked_order(order, length):
    require(len(order) == length and set(order) == set(range(length)), "not a section permutation")
    return tuple(order)


def move_to_rank(residual, moved, rank):
    members = set(moved)
    block = tuple(i for i in residual if i in members)
    remaining = tuple(i for i in residual if i not in members)
    return remaining[:rank] + block + remaining[rank:]


def required_front_rank(residual):
    """Smallest appended rank list that yields this order plus the untouched E1 suffix."""
    for i in range(len(residual) - 1, 0, -1):
        if residual[i - 1] > residual[i]:
            return residual[:i]
    return ()


class Fixture:
    def __init__(self, root):
        self.hashes = read_json(root / "input-hashes.json")
        required = {"freeze.json", "artifact-metadata.json", "sections.tsv", "explicit.tsv", "edges.tsv"}
        require(required <= self.hashes.keys(), "incomplete input hash manifest")
        for path, expected in self.hashes.items():
            require(digest((root / path).read_bytes()) == expected, f"input hash mismatch: {path}")
        self.freeze = read_json(root / "freeze.json")
        self.meta = read_json(root / "artifact-metadata.json")
        self.history = {r["metric"]: r for r in read_tsv(root / "../../E1_LAYOUT_COMPARISON.tsv")}
        self.graph_reference = read_json(root / "../3.2b2b/fixed-graph.json")["groups"]
        self.layout_reference = read_json(root / "../3.2b2b/layout.json")
        scope = self.freeze["scope"]

        rows = read_tsv(root / "sections.tsv")
        require([int(row["id"]) for row in rows] == list(range(scope["sections"])), "section IDs mismatch")
        self.sections = tuple(Section(int(r["size"]), int(r["alignment"]),
                                      bool(int(r["unique_final_entry_candidate"]))) for r in rows)
        for s in self.sections:
            require(s.size > 0 and s.alignment > 0 and (s.alignment & (s.alignment - 1)) == 0,
                    "invalid input section size/alignment")
        self.observed = {g: tuple(int(r[g]) for r in rows) for g in GROUPS}
        self.prefix = tuple(range(scope["explicit_sections"]))
        self.order = {g: tuple(sorted(range(len(rows)), key=self.observed[g].__getitem__)) for g in GROUPS}
        self.residual = self.order["R-E1"][len(self.prefix):]
        require(self.order["R-E1"] == tuple(range(len(rows))) and self.order["R-E0"][:len(self.prefix)] == self.prefix,
                "E0/E1 frozen prefix mismatch")
        self.functions = tuple(tuple(int(r[k]) for k in ("id", "startup", "offset", "size"))
                               for r in read_tsv(root / "explicit.tsv"))
        require(tuple(f[0] for f in self.functions) == self.prefix, "explicit identities mismatch")
        require(sum(f[1] for f in self.functions) == scope["startup_functions"], "startup count mismatch")
        for i, phase0, off, size in self.functions:
            require(phase0 in (0, 1) and 0 <= off and 0 < size <= self.sections[i].size - off,
                    "invalid function section bounds")

        edge_rows = read_tsv(root / "edges.tsv")
        self.expected_edges = {g: tuple(tuple(int(r[f"{g}_{k}"]) for k in (*DISTANCES[:2], "both_centers_x2", "gap"))
                                        for r in edge_rows) for g in GROUPS}
        pairs = [(int(r["caller"]), int(r["callee"]), int(r["weight"])) for r in edge_rows]
        require(len(pairs) == scope["edges"] and sum(w for _, _, w in pairs) == scope["weight"], "graph scope mismatch")
        require(len({(a, b) for a, b, _ in pairs}) == len(pairs), "duplicate graph edges")
        limit = len(self.prefix)
        for a, b, w in pairs:
            require(0 <= a < len(rows) and 0 <= b < len(rows) and a != b and w > 0, "invalid graph edge")
        self.edges = tuple(Edge(a, b, w, ("O" if a < limit else "R") + "-" + ("O" if b < limit else "R"))
                           for a, b, w in pairs)
        hot = sum(e.weight for e in self.edges[:12])
        require(hot == 1060 and self.edges[0].weight == 324
                and (hot - self.edges[11].weight) * 5 < 4 * scope["weight"] <= hot * 5,
                "hot80 or CABAC identity mismatch")
        self.hot = self.endpoints(self.edges[:12])
        self.graph = self.endpoints(self.edges)

    @staticmethod
    def endpoints(edges):
        return sorted({i for e in edges for i in (e.caller, e.callee)})

    def place(self, order, reference):
        meta = self.meta[reference]
        return pack(self.sections, order, meta["text_base"], meta["synthetic_tail"])

    def spans(self, addresses):
        explicit = [(addresses[i] + offset, addresses[i] + offset + size) for i, _, offset, size in self.functions]
        return {
            "startup": [span for span, row in zip(explicit, self.functions) if row[1]],
            "all_explicit": explicit,
            "hot80": [(addresses[i], addresses[i] + self.sections[i].size) for i in self.hot],
            "all_graph": [(addresses[i], addresses[i] + self.sections[i].size) for i in self.graph],
        }

    def metrics(self, placement, reference, retain_edge_rows=False):
        positions = placement.addresses
        totals = {label: [0, 0, 0, 0, 0] for label in CLASSES}
        edge_results = []
        for e in self.edges:
            d = distances(positions[e.caller], positions[e.callee],
                          self.sections[e.caller].size, self.sections[e.callee].size)
            edge_results.append(d)
            labels = ("all", e.category) if e.category == e.direction else ("all", e.category, e.direction)
            for label in labels:
                t = totals[label]
                t[0] += 1
                t[1] += e.weight
                for k in range(3):
                    t[2 + k] += e.weight * d[k]
        base, offset, _ = self.meta[reference]["exec_segment"]
        pages = {}
        for label, va in self.spans(positions).items():
            file = [(a - base + offset, b - base + offset) for a, b in va]
            pages[label] = {f"{size}_{coord}": footprint(intervals, size)
                            for size in PAGE_SIZES for coord, intervals in (("va", va), ("file", file))}
        answer = {
            "text_bytes": placement.text_size, "padding_bytes": placement.padding, "pages": pages,
            "classes": {label: {"edges": t[0], "weight": t[1], "weighted_sums_x2_centers": t[2:],
                                "means_bytes": [t[2] / t[1], t[3] / t[1], t[4] / (2 * t[1])]}
                        for label, t in totals.items()},
            "cabac": dict(zip((*DISTANCES, "gap"), (*edge_results[0][:2], edge_results[0][2] / 2, edge_results[0][3]))),
        }
        if retain_edge_rows:
            answer["edge_values_x2_centers"] = edge_results
        return answer

    def validate(self):
        report = {}
        for g in GROUPS:
            observed = self.observed[g]
            order = checked_order(self.order[g], len(self.sections))
            p = self.place(order, g)
            measured = self.metrics(p, g, retain_edge_rows=True)
            deltas = [b - a for a, b in zip(observed, p.addresses)]
            edge_error = max(abs(value - expected) / (2 if j == 2 else 1)
                             for result, target in zip(measured["edge_values_x2_centers"], self.expected_edges[g])
                             for j, (value, expected) in enumerate(zip(result, target)))
            page_error = 0
            for ours, previous in (("startup", "startup_functions"), ("all_explicit", "all_ordered_functions"),
                                   ("hot80", "original_hot_80pct_endpoint_pages"), ("all_graph", "all_endpoint_pages")):
                reference = self.layout_reference[g] if ours in ("startup", "all_explicit") else self.graph_reference[g]
                group_sizes = reference[previous]["sizes"]
                for size in PAGE_SIZES:
                    for coord in ("va", "file"):
                        target = group_sizes[str(size)][f"{coord}_pages"]
                        page_error = max(page_error, abs(measured["pages"][ours][f"{size}_{coord}"] - target))
                union = interval_bytes(self.spans(p.addresses)[ours])
                require(union == reference[previous]["virtual_bytes"], f"{g}: code range union differs: {ours}")
            padding_error = p.padding - int(self.history["text_padding_bytes"][g])
            text_error = p.text_size - self.meta[g]["text_size"]
            tail_error = p.synthetic_address - self.meta[g]["synthetic_tail"]["address"]
            alignment_violations = sum(va % sec.alignment != 0 for va, sec in zip(p.addresses, self.sections))
            segment_va, _, segment_size = self.meta[g]["exec_segment"]
            code_base = self.meta[g]["text_base"]
            text_file_backed = segment_va <= code_base <= p.synthetic_address and code_base + p.text_size <= segment_va + segment_size
            require(text_file_backed, f"{g}: modeled text not within retained executable segment")
            for label, goal, expected in zip(DISTANCES, measured["classes"]["all"]["means_bytes"],
                                             ("weighted_start_distance_mean", "weighted_midpoint_distance_mean",
                                              "weighted_both_centers_distance_mean")):
                require(abs(goal - float(self.history[expected][g])) < 0.000001, f"{g}: {label} mean mismatch")
            report[g] = {
                "sections": len(deltas), "different_addresses": sum(d != 0 for d in deltas),
                "max_abs_address_error": max(abs(d) for d in deltas), "alignment_violations": alignment_violations,
                "edge_rows": len(self.edges), "max_abs_per_edge_error_bytes": edge_error,
                "max_abs_page_count_error": page_error, "text_padding_error_bytes": padding_error,
                "text_size_error_bytes": text_error, "synthetic_tail_address_error_bytes": tail_error,
            }
            gate = self.freeze["calibration"]
            require(report[g]["max_abs_address_error"] <= gate["allowed_section_address_error_bytes"]
                    and edge_error <= gate["allowed_per_edge_distance_error_bytes"]
                    and page_error <= gate["allowed_page_count_error"]
                    and abs(padding_error) <= gate["allowed_text_padding_error_bytes"]
                    and text_error == tail_error == alignment_violations == 0,
                    f"{g}: calibration failed: {report[g]}")
        return report

    def variants(self):
        base = "R-E1"
        observed = self.place(self.order[base], base)
        baseline = self.metrics(observed, base)
        cutoff = len(self.prefix)

        incident = defaultdict(int)
        neighbors = defaultdict(set)
        for edge in self.edges:
            if edge.category == "O-R/R-O":
                member = edge.caller if edge.direction == "R-O" else edge.callee
                incident[member] += edge.weight
            if edge.category == "R-R":
                neighbors[edge.caller].add(edge.callee)
                neighbors[edge.callee].add(edge.caller)

        priority = tuple(sorted(incident, key=lambda u: (-incident[u], u)))
        simple = priority + tuple(i for i in self.residual if i not in incident)
        units = {(i,) for i in incident}
        for i in incident:
            seen, pending = {i}, [i]
            while pending:
                extras = neighbors[pending.pop()] - seen
                seen.update(extras)
                pending.extend(sorted(extras))
            units.add(tuple(sorted(seen)))

        def evaluate(residual):
            placed = self.place(self.prefix + residual, base)
            require(placed.addresses[:cutoff] == observed.addresses[:cutoff], "H1 changed fixed prefix")
            return self.metrics(placed, base)

        residual = self.residual
        current = baseline
        trace = []
        evaluated = 0
        search = self.freeze["search"]
        ranks = search["residual_insertion_ranks_zero_based"]
        for _ in range(search["max_passes"]):
            best = (objective(current), residual, current, None)
            trial_orders = set()
            for unit in sorted(units):
                for rank in ranks:
                    trial = move_to_rank(residual, unit, rank)
                    if trial == residual or trial in trial_orders:
                        continue
                    trial_orders.add(trial)
                    result = evaluate(trial)
                    evaluated += 1
                    gates = gate_results(result, baseline, self.freeze["acceptance"])
                    if objective(result) < best[0] and all(gates[k] for k in GUARDRAILS):
                        best = objective(result), trial, result, {"sections": unit, "rank": rank}
            _, next_residual, next_result, move = best
            if move is None:
                break
            trace.append({**move, "objective_after": best[0]})
            residual, current = next_residual, next_result
        checked_order(self.prefix + simple, len(self.sections))
        checked_order(self.prefix + residual, len(self.sections))
        return {"STABLE_PULL": simple, "H1_BOUNDARY": residual}, trace, evaluated

    def boundary_lower_bound(self):
        """Relax non-overlap by letting each cross edge use its closest legal R slot."""
        observed = self.observed["R-E1"]
        end = max(observed[i] + self.sections[i].size for i in self.prefix)
        weight = 0
        total = [0, 0, 0]
        for edge in self.edges:
            if edge.category != "O-R/R-O":
                continue
            a, b = edge.caller, edge.callee
            address_a = observed[a] if edge.direction == "O-R" else align_up(end, self.sections[a].alignment)
            address_b = observed[b] if edge.direction == "R-O" else align_up(end, self.sections[b].alignment)
            for j, d in enumerate(distances(address_a, address_b, self.sections[a].size, self.sections[b].size)[:3]):
                total[j] += edge.weight * d
            weight += edge.weight
        return {"boundary_va": end, "weight": weight,
                "relaxed_means_bytes": [total[0] / weight, total[1] / weight, total[2] / (2 * weight)]}


GUARDRAILS = ("startup_pages", "hot80_pages", "padding", "O-O", "R-R", "CABAC", "other_distances")


def objective(metrics):
    stats = metrics["classes"]
    return stats["O-R/R-O"]["weighted_sums_x2_centers"][1], stats["all"]["weighted_sums_x2_centers"][1], metrics["padding_bytes"]


def gate_results(candidate, baseline, limits):
    a, b = (r["classes"] for r in (candidate, baseline))

    def sums(group):
        return a[group]["weighted_sums_x2_centers"], b[group]["weighted_sums_x2_centers"]

    def improve(group, bps):
        trial, ref = sums(group)
        return 10000 * trial[1] <= (10000 - bps) * ref[1]

    def pages_within(group, tolerance):
        return all(value <= baseline["pages"][group][key] + tolerance
                   for key, value in candidate["pages"][group].items())

    return {
        "cross_gain": improve("O-R/R-O", limits["minimum_cross_midpoint_improvement_bps"]),
        "global_gain": improve("all", limits["minimum_all_midpoint_improvement_bps"]),
        "startup_pages": pages_within("startup", limits["maximum_startup_page_growth_each_coordinate"]),
        "hot80_pages": pages_within("hot80", limits["maximum_hot80_page_growth_each_coordinate"]),
        "padding": candidate["padding_bytes"] <= baseline["padding_bytes"] + limits["maximum_padding_growth_bytes"],
        "O-O": a["O-O"] == b["O-O"],
        "R-R": all(10000 * x <= (10000 + limits["maximum_rr_regression_bps_each_distance"]) * y
                   for x, y in zip(*sums("R-R"))),
        "CABAC": all(x <= baseline["cabac"][k] + limits["maximum_cabac_regression_bytes_each_distance_and_gap"]
                     for k, x in candidate["cabac"].items()),
        "other_distances": all(x <= y for key in ("O-R/R-O", "all") for j, (x, y) in enumerate(zip(*sums(key))) if j != 1),
    }


def expressibility(fixture, residual):
    front = required_front_rank(residual)
    return {
        "compatible_with_current_199_name_overlay": residual == fixture.residual,
        "extra_front_ranks_for_ideal_stable_overlay": len(front),
        "extra_ranks_with_unique_final_entry_candidate": sum(fixture.sections[i].entry_candidate for i in front),
        "verified_in_new_link": False,
    }


def comparison_tsv(path, cases):
    rows = [("case", "evidence", "metric", "scope", "unit", "value")]
    for case, spec in cases.items():
        m = spec["metrics"]

        def add(metric, scope, unit, value):
            rows.append((case, spec["evidence"], metric, scope, unit, value))

        for label, stats in m["classes"].items():
            add("edge_count", label, "edges", stats["edges"])
            add("total_weight", label, "weight", stats["weight"])
            for metric, value in zip(DISTANCES, stats["means_bytes"]):
                add(metric, label, "B", f"{value:.6f}")
        for label, counts in m["pages"].items():
            for page, count in counts.items():
                add(f"pages_{page}", label, "pages", count)
        for metric, value in m["cabac"].items():
            add(metric, "CABAC", "B", value)
        for label in ("text_bytes", "padding_bytes"):
            add(label, ".text", "B", m[label])
        for label, value in spec.get("gates", {}).items():
            add(label, "gate_vs_E1", "bool", str(value).lower())
        for label, value in spec.get("expressibility", {}).items():
            add(label, "expressibility", "bool" if isinstance(value, bool) else "ranks",
                str(value).lower() if isinstance(value, bool) else value)
    write_tsv(path, rows)


def run(fixture, output, validation_only=False):
    validation = fixture.validate()
    output.mkdir(parents=True, exist_ok=True)
    (output / "model-validation.json").write_text(json.dumps(validation, indent=2) + "\n")
    if validation_only:
        return

    variants, trace, evaluated = fixture.variants()
    orders = {**fixture.order, **{k: fixture.prefix + v for k, v in variants.items()}}
    cases = {}
    for case, order in orders.items():
        observed = case in GROUPS
        reference = case if observed else "R-E1"
        placement = fixture.place(order, reference)
        m = fixture.metrics(placement, reference, retain_edge_rows=True)
        row = {"evidence": "RECONSTRUCTED" if observed else "MODEL_ONLY", "metrics": m}
        cases[case] = row
        if case == "R-E1" or not observed:
            row["expressibility"] = expressibility(fixture, order[len(fixture.prefix):])
            row["gates"] = gate_results(m, cases["R-E1"]["metrics"], fixture.freeze["acceptance"])

    result = {
        "freeze_sha256": fixture.hashes["freeze.json"],
        "calibration_passed": True,
        "boundary_lower_bound": fixture.boundary_lower_bound(),
        "candidate_trials": evaluated, "moves": trace,
        "h1_passed_model_gates": all(cases["H1_BOUNDARY"]["gates"].values()),
        "cases": cases,
        "unknown": ["new ELF and actual section ordering", "new linker-synthesized thunks and relocations",
                    "new PT_LOAD and unwind layout", "runtime page faults, RSS/PSS and performance"],
    }
    (output / "simulation.json").write_text(json.dumps(result, indent=2) + "\n")
    comparison_tsv(output / "HYBRID_LAYOUT_COMPARISON.tsv", cases)
    write_tsv(output / "modeled-orders.tsv", [("index", *variants),
                                             *[(i, *(orders[k][i] for k in variants)) for i in range(len(fixture.sections))]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--validation-only", action="store_true")
    args = parser.parse_args()
    run(Fixture(args.inputs), args.output, args.validation_only)


if __name__ == "__main__":
    main()
