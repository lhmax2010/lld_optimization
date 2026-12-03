#!/usr/bin/env python3
"""Measure single-edge reachability in archived Tizen inventories."""

import argparse
from collections import Counter, defaultdict
import csv
from difflib import SequenceMatcher
from functools import lru_cache
import gzip
import io
import json
from pathlib import Path
import re
import sys

NAMESPACES = ("runtime", "ramdisk.img", "ramdisk-recovery.img")
LOOKUP = {"dlopen", "dlmopen", "dlsym", "dlvsym", "g_module_open", "g_module_symbol",
          "g_module_open_full", "lt_dlopen", "lt_dlsym"}
PLUGIN_PATH = re.compile(
    r"/(?:[^/]*(?:plugin|module|backend|extensions|providers)[^/]*)/"
    r"|/(?:libgst[^/]+|[^/]+-plugin)\.so(?:\.|$)"
)
PLUGIN_EXPORT = re.compile(r"^(XW_Initialize|PyInit_|g_module_check_init|gst_plugin_.*_get_desc)")
INIT_TAGS = {12, 13, 25, 26, 32}  # DT_INIT/FINI, DT_INIT/FINI_ARRAY, DT_PREINIT_ARRAY
SPECIAL_TAGS = {0x6FFFFEFC, 0x6FFFFEFB, 0x7FFFFFFF, 0x7FFFFFFD, 0x6FFFFEFA}


def archived_rows(previous, label, namespace, name):
    prefix = label if name == "edge-screen" else f"{label}-{namespace.removesuffix('.img')}"
    with gzip.open(previous / f"{prefix}-{name}.csv.gz", "rt") as stream:
        return list(csv.DictReader(stream))


def csv_output(path, fields):
    raw = path.open("wb")
    zip_stream = gzip.GzipFile(fileobj=raw, filename="", mode="wb", mtime=0)
    stream = io.TextIOWrapper(zip_stream, encoding="utf-8", newline="")
    writer = csv.DictWriter(stream, fields, lineterminator="\n")
    writer.writeheader()
    return raw, stream, writer


def plugin_like(path, exported_names):
    return bool(PLUGIN_PATH.search(path) or any(PLUGIN_EXPORT.match(n) for n in exported_names))


def library_kind(path, namespace, stub):
    if stub:
        return "glibc-compat"
    if namespace != "runtime":
        return "boot"
    return "interpreter/libc" if Path(path).name in {"ld-linux.so.3", "libc.so.6"} else "ordinary"


def binding_changes(before, after, exports, imports):
    """Compare first providers only for keys on objects that cross a scope boundary/order."""
    if before == after:
        return 0, 0, 0
    retained = set(before) & set(after)
    common_before = [x for x in before if x in retained]
    common_after = [x for x in after if x in retained]
    moved = set(before) ^ set(after)
    if common_before != common_after:
        matcher = SequenceMatcher(None, common_before, common_after, autojunk=False)
        stable = {x for i, _, n in matcher.get_matching_blocks() for x in common_before[i:i + n]}
        moved.update(retained - stable)
    affected = set().union(*(exports[x] for x in moved))
    strong = strong_lost = weak = 0
    for importer in sorted(retained):
        for key, (is_weak, is_copy) in imports[importer].items():
            if key not in affected:
                continue
            original = next((x for x in before if key in exports[x] and not (is_copy and x == importer)), None)
            alternate = next((x for x in after if key in exports[x] and not (is_copy and x == importer)), None)
            if original != alternate:
                if is_weak:
                    weak += 1
                else:
                    strong += 1
                    strong_lost += alternate is None
    return strong, strong_lost, weak


def scan(label, namespace, graph, loader_config, prior, lookup_keys, stubs, edges_out, contexts_out):
    graph.lookup = lru_cache(maxsize=None)(graph.lookup)
    graph.resolve = lru_cache(maxsize=None)(graph.resolve)
    records = graph.records
    exports, export_names, imports, init, lookup, plugins, special, anchors = {}, {}, {}, set(), set(), set(), set(), {}
    symbol_coverage = sum("imports" in graph.extra[p] for p in records)
    preload = any(name == "/etc/ld.so.preload" and any(line.partition("#")[0].strip()
                  for line in data.splitlines()) for name, data in loader_config)
    for path, record in records.items():
        entry = graph.extra[path]
        exported = entry.get("exports", ())
        imported = entry.get("imports", ())
        exports[path] = {key for sym in exported for key in lookup_keys(sym)}
        export_names[path] = {sym[0] for sym in exported}
        imports[path] = {(s[0], s[1]): (s[2] == 2, "20" in s[11]) for s in imported}
        if INIT_TAGS.intersection(tag for tag, _ in record["dynamic_tags"]):
            init.add(path)
        if any(n in LOOKUP for n, _ in imports[path]):
            lookup.add(path)
        if plugin_like(path, export_names[path]):
            plugins.add(path)
        if SPECIAL_TAGS.intersection(tag for tag, _ in record["dynamic_tags"]):
            special.add(path)
        anchors[path] = {name for name, _, _ in record["version_needs"]}
    reach, missing, reverse, exec_targets = {}, {}, defaultdict(list), {}
    for row in archived_rows(prior, label, namespace, "closure"):
        root = row["path"]
        reach[root] = (root, *json.loads(row["closure"]))
        missing[root] = {(p, n) for p, n, _ in json.loads(row["unresolved"])}
        replay, edges = graph.closure(root)
        assert reach[root] == (root, *replay), (label, namespace, root)
        assert missing[root] == {(p, n) for p, _, n, t, _ in edges if t is None}
        if records[root]["interpreter"]:
            exec_targets[root] = {(p, i): t for p, i, _, t, _ in edges}
            for member in reach[root]:
                reverse[member].append(root)
    files = set(reach)
    roots = {p for p in files if records[p]["interpreter"]}
    counts = Counter(dynamic_elfs=len(files), executable_roots=len(roots), symbol_covered_elfs=symbol_coverage)
    lost_paths, lost_exes, owners = defaultdict(set), defaultdict(set), defaultdict(set)
    screened = {(r["path"], int(r["index"])) for r in archived_rows(prior, label, namespace, "edge-screen")} if namespace == "runtime" else set()
    class_counts, combinations, reasons = Counter(), Counter(), Counter()
    for edge in archived_rows(prior, label, namespace, "needed"):
        owner, request, target = (edge[x] for x in ("path", "needed", "target"))
        index = int(edge["index"])
        assert records[owner]["needed"][index] == request
        counts["all_edges"] += 1
        counts["previous_screen_edges"] += (owner, index) in screened
        counts["compat_edges"] += request in stubs
        kind = library_kind(target, namespace, request in stubs)
        risk = set()
        direct_strong = direct_weak = 0
        evaluated = owner_lost = affected_exes = pure_order_exes = 0
        all_lost, all_exes = set(), set()
        total_strong = total_strong_lost = total_weak = 0
        if not target:
            risk.add("baseline-unresolved-target")
        else:
            soname = records[target]["soname"]
            if {request, soname} & anchors[owner]:
                risk.add("direct-version-anchor")
            for key, (weak, _) in imports[owner].items():
                if key in exports[target]:
                    direct_weak += weak
                    direct_strong += not weak
                elif key[0] in export_names[target]:
                    risk.add("direct-name-overlap-other-version")
            if direct_strong:
                risk.add("direct-strong-match")
            if direct_weak:
                risk.add("direct-weak-match")
            if kind == "interpreter/libc":
                risk.add("loader-or-libc")

        blocked = not target or bool(risk & {"direct-version-anchor", "direct-strong-match", "loader-or-libc"})
        if not blocked:
            if kind == "glibc-compat":
                risk.add("glibc-compat")
            if "imports" not in graph.extra[owner] or "exports" not in graph.extra[target]:
                risk.add("symbol-evidence-missing")
            if owner not in roots:
                risk.add("unknown-host-scope")
            if preload:
                risk.add("image-preload")
            if owner in lookup:
                risk.add("owner-dynamic-lookup")
            if owner in plugins:
                risk.add("owner-plugin")
            evaluated = 1
            for root in sorted({owner, *reverse[owner]}):
                before = reach[root]
                if root in exec_targets and exec_targets[root].get((owner, index)) != target:
                    risk.add("target-differs-by-loader-scope")
                replay, alt_edges = graph.closure(root, (owner, index))
                after = (root, *replay)
                remaining = set(after)
                lost = set(before) - remaining
                added = remaining - set(before)
                same_order = before == after
                current_missing = {(p, n) for p, _, n, t, _ in alt_edges if not t}
                introduced = current_missing - missing[root]
                if missing[root]:
                    risk.add("baseline-incomplete-scope")
                if introduced:
                    risk.add("new-unresolved-edge")
                if root == owner:
                    owner_lost = len(lost)
                if root in roots:
                    if lost:
                        affected_exes += 1
                        all_exes.add(root)
                    elif not same_order:
                        pure_order_exes += 1
                all_lost.update(lost)
                if lost & init:
                    risk.add("lost-init-or-fini")
                if lost & plugins:
                    risk.add("lost-plugin")
                if lost & lookup or (lost and remaining & lookup):
                    risk.add("scope-dynamic-lookup")
                if (lost | remaining) & special:
                    risk.add("audit-filter-namespace-tag")
                if added:
                    risk.add("new-or-alternate-dso")
                lost_names = {f for p in lost for f in (records[p]["soname"], Path(p).name) if f}
                if lost_names and any(anchors[p] & lost_names for p in remaining):
                    risk.add("transitive-version-anchor")
                if not lost and not added and not same_order:
                    risk.add("same-members-scope-order-change")
                strong, unavailable, weak = binding_changes(before, after, exports, imports)
                total_strong += strong
                total_strong_lost += unavailable
                total_weak += weak
                if strong:
                    risk.add("modeled-strong-provider-change")
                if unavailable:
                    risk.add("modeled-strong-provider-loss")
                if weak:
                    risk.add("modeled-weak-provider-change")
                if lost or added or not same_order or introduced or root == owner:
                    contexts_out.writerow(dict(
                        image=label, namespace=namespace, owner=owner, edge_index=index, needed=request,
                        root=root, root_has_interp=int(root in roots), lost=json.dumps(sorted(lost)),
                        added=json.dumps(sorted(added)), scope_order_changed=int(not same_order),
                        baseline_unresolved=len(missing[root]), introduced_unresolved=len(introduced),
                        strong_provider_changes=strong, strong_provider_losses=unavailable, weak_provider_changes=weak,
                        lost_pt_load_filesz=sum(records[p]["load_filesz_sum"] for p in lost),
                    ))
        blockers = {"new-unresolved-edge", "transitive-version-anchor", "modeled-strong-provider-loss"}
        category = ("keep" if blocked or risk & blockers
                    else "runtime-review" if risk else "high-confidence")
        result = ("not-modeled" if not evaluated else "exec-closure-drop" if affected_exes
                  else "owner-only-closure-drop" if owner_lost else "direct-edge-only")
        counts["evaluated"] += evaluated
        counts["direct_unresolved"] += not bool(target)
        class_counts[category] += 1
        combinations[f"{category}/{result}"] += 1
        owners[category].add(owner)
        lost_paths[category].update(all_lost)
        lost_exes[category].update(all_exes)
        reasons.update(risk)
        edges_out.writerow(dict(
            image=label, namespace=namespace, owner=owner, package=records[owner].get("package", ""),
            owner_sha256=records[owner]["sha256"], edge_index=index, needed=request, target=target,
            target_sha256=records[target]["sha256"] if target else "", category=category, effect=result, kind=kind,
            direct_matching_strong=direct_strong, direct_matching_weak=direct_weak,
            owner_lost_objects=owner_lost, executable_roots_with_loss=affected_exes,
            executable_roots_with_order_only=pure_order_exes, lost_unique_paths=len(all_lost),
            lost_paths=json.dumps(sorted(all_lost)), risks=" ".join(sorted(risk)),
            strong_changes_over_contexts=total_strong, strong_losses_over_contexts=total_strong_lost,
            weak_changes_over_contexts=total_weak, previously_screened=int((owner, index) in screened),
        ))
    return dict(counts=dict(counts), classifications=dict(class_counts), classification_by_effect=dict(combinations),
                reasons=dict(reasons), owner_paths_by_class={k: len(v) for k, v in owners.items()},
                distinct_lost_paths_by_class={k: len(v) for k, v in lost_paths.items()},
                distinct_exec_roots_with_loss_by_class={k: len(v) for k, v in lost_exes.items()})


EDGE_FIELDS = """image namespace owner package owner_sha256 edge_index needed target target_sha256 category effect kind
direct_matching_strong direct_matching_weak owner_lost_objects executable_roots_with_loss executable_roots_with_order_only
lost_unique_paths lost_paths risks strong_changes_over_contexts strong_losses_over_contexts weak_changes_over_contexts
previously_screened""".split()
CONTEXT_FIELDS = """image namespace owner edge_index needed root root_has_interp lost added scope_order_changed
baseline_unresolved introduced_unresolved strong_provider_changes strong_provider_losses weak_provider_changes
lost_pt_load_filesz""".split()


def publish_views(out):
    def write_view(source, dest, fields, selected, order):
        with gzip.open(out / source, "rt") as stream:
            rows = sorted((row for row in csv.DictReader(stream) if selected(row)), key=order)
        with (out / dest).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fields, delimiter="\t", extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    def baseline_runtime(row):
        return (row["image"], row["namespace"]) == ("baseline", "runtime")

    write_view(
        "edges.csv.gz", "baseline-executable-candidates.tsv",
        """owner package needed kind category target owner_sha256 executable_roots_with_loss lost_paths risks""".split(),
        lambda row: baseline_runtime(row) and row["effect"] == "exec-closure-drop",
        lambda row: (-int(row["executable_roots_with_loss"]), row["owner"], row["needed"]),
    )
    write_view(
        "contexts.csv.gz", "libpsl-closure.tsv",
        "root lost lost_pt_load_filesz strong_provider_changes weak_provider_changes".split(),
        lambda row: baseline_runtime(row) and row["owner"] == "/usr/lib/libpsl.so.5.3.2"
        and row["needed"] == "libicuuc.so.78" and row["root_has_interp"] == "1" and row["lost"] != "[]",
        lambda row: row["root"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--supplements", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.previous.resolve()))
    from graph import CASES, STUBS, load_json, lookup_keys, make_graph

    args.out.mkdir(parents=True, exist_ok=True)
    edge_raw, edge_stream, edges = csv_output(args.out / "edges.csv.gz", EDGE_FIELDS)
    context_raw, context_stream, contexts = csv_output(args.out / "contexts.csv.gz", CONTEXT_FIELDS)
    summary = {}
    with edge_raw, edge_stream, context_raw, context_stream:
        for label in CASES:
            supplemental = load_json(args.supplements / f"{label}-supplement.json.gz")
            summary[label] = {}
            for namespace in NAMESPACES:
                graph = make_graph(label, supplemental, namespace)
                config = supplemental["loader_config"] if namespace == "runtime" else supplemental["boot_configs"][namespace]
                summary[label][namespace] = scan(
                    label, namespace, graph, config, args.previous, lookup_keys, STUBS, edges, contexts,
                )
                print(label, namespace, summary[label][namespace]["counts"], flush=True)
                # The resolver is cached only for the current namespace.
                graph.lookup.cache_clear()
                graph.resolve.cache_clear()
            del supplemental
    (args.out / "edge-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    publish_views(args.out)


if __name__ == "__main__":
    main()
