#!/usr/bin/env python3
"""Aggregate immutable G0 raw snapshots without double-counting shared pages."""
import collections
import csv
import gzip
import json
import pathlib
import re
import statistics

OUT = pathlib.Path(__file__).resolve().parent
FIELDS = ("Rss", "Pss", "Private_Dirty", "Private_Clean", "Shared_Clean",
          "Shared_Dirty", "SwapPss")
KEY = {name: ("swap_pss_kib" if name == "SwapPss" else name.lower() + "_kib") for name in FIELDS}
HEADER = re.compile(r"^([0-9a-f]+)-([0-9a-f]+) ([-rwxps]{4}) ([0-9a-f]+) "
                    r"([0-9a-f]{2}:[0-9a-f]{2}) (\d+)(?:\s+(.*))?$")
BLOCK = re.compile(r"^@@G0_FILE_BEGIN@@ (\S+) (\S+)\n(.*?)\n"
                   r"@@G0_FILE_END@@ \1 \2 (\d+)$", re.M | re.S)
INTEGER = re.compile(r"^(\w+):\s+(\d+) kB$", re.M)


def read_blocks(path):
    with gzip.open(path, "rt", errors="replace") as stream:
        raw = stream.read().replace("\r", "")
    blocks = {}
    for match in BLOCK.finditer(raw):
        pid, kind, body, code = match.groups()
        blocks[(pid, kind)] = (body, int(code))
    return raw, blocks


def starttime(text):
    close = text.rfind(")")
    if close < 0:
        raise ValueError("invalid /proc stat")
    return int(text[close+2:].split()[19])


def metrics(text):
    values = {name: 0 for name in FIELDS}
    seen = set()
    for name, value in INTEGER.findall(text):
        if name in values:
            values[name] = int(value)
            seen.add(name)
    return values, seen


def maps_headers(text):
    result = []
    for line in text.splitlines():
        match = HEADER.match(line)
        if match:
            a, b, perms, offset, dev, inode, path = match.groups()
            result.append((a, b, perms, offset, dev, inode, path or ""))
    return result


def parse_smaps(text):
    result = []
    current = None
    for line in text.splitlines():
        match = HEADER.match(line)
        if match:
            if current:
                result.append(current)
            a, b, perms, offset, dev, inode, path = match.groups()
            current = dict(header=(a, b, perms, offset, dev, inode, path or ""),
                           metrics={k: 0 for k in FIELDS}, seen=set())
        elif current:
            field = INTEGER.match(line)
            if field and field[1] in current["metrics"]:
                current["metrics"][field[1]] = int(field[2])
                current["seen"].add(field[1])
    if current:
        result.append(current)
    return result


def process_snapshot(blocks, index):
    pids = sorted({pid for pid, _ in blocks if pid.isdigit()}, key=int)
    processes, mappings, exclusions = [], [], collections.Counter()
    for pid in pids:
        files = {kind: blocks.get((pid, kind)) for kind in
                 ("stat_before", "stat_after", "status", "maps", "smaps", "smaps_rollup", "exe")}
        if files["maps"] and files["maps"][1] == 0 and not files["maps"][0].strip():
            exclusions["kernel_or_empty_maps"] += 1
            continue
        required = ("stat_before", "stat_after", "status", "maps", "smaps", "smaps_rollup")
        if any(files[k] is None or files[k][1] != 0 for k in required):
            exclusions["missing_or_failed_proc_read"] += 1
            continue
        try:
            before = starttime(files["stat_before"][0])
            after = starttime(files["stat_after"][0])
        except (ValueError, IndexError):
            exclusions["invalid_stat"] += 1
            continue
        if before != after:
            exclusions["pid_reuse"] += 1
            continue
        map_ids = maps_headers(files["maps"][0])
        smaps = parse_smaps(files["smaps"][0])
        if map_ids != [m["header"] for m in smaps]:
            exclusions["mapping_drift"] += 1
            continue
        rollup, seen = metrics(files["smaps_rollup"][0])
        if not set(FIELDS).issubset(seen) or any(not set(FIELDS).issubset(m["seen"]) for m in smaps):
            exclusions["missing_metric"] += 1
            continue
        # smaps prints integer kB per VMA; rollup accumulates before rounding.
        # A gap below one kB per VMA is expected even for a stable process.
        rounding_gap = rollup["Pss"] - sum(m["metrics"]["Pss"] for m in smaps)
        if abs(rounding_gap) > max(16, len(smaps)):
            exclusions["non_atomic_pss"] += 1
            continue
        status = files["status"][0]
        name = re.search(r"^Name:\s*(.*)$", status, re.M)
        uid = re.search(r"^Uid:\s*(\d+)", status, re.M)
        exe = files["exe"][0].strip() if files["exe"] and files["exe"][1] == 0 else "UNKNOWN"
        code_rss = sum(m["metrics"]["Rss"] for m in smaps if "x" in m["header"][2])
        process = dict(snapshot=index, pid=int(pid), starttime=before,
                       name=name[1] if name else "UNKNOWN", uid=uid[1] if uid else "UNKNOWN",
                       exe=exe, code_rss_kib=code_rss, pss_rounding_gap_kib=rounding_gap,
                       **{KEY[k]: rollup[k] for k in FIELDS})
        processes.append(process)
        for m in smaps:
            a, b, perms, offset, dev, inode, path = m["header"]
            if not path.startswith("/") or inode == "0":
                continue
            mappings.append(dict(snapshot=index, pid=int(pid), starttime=before,
                                 dev=dev, inode=inode, path=path,
                                 executable="x" in perms,
                                 code_rss_kib=m["metrics"]["Rss"] if "x" in perms else 0,
                                 **{KEY[k]: m["metrics"][k] for k in FIELDS}))
    return pids, processes, mappings, exclusions


def csv_write(path, records):
    if not records:
        return
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def grouped(records, key_fields):
    result = []
    for key, rows in sorted(_groups(records, key_fields).items()):
        record = dict(zip(key_fields, key))
        record["mapped_processes"] = len({(r["pid"], r["starttime"]) for r in rows})
        for field in ("rss_kib", "pss_kib", "private_dirty_kib", "private_clean_kib",
                      "shared_clean_kib", "shared_dirty_kib", "swap_pss_kib", "code_rss_kib"):
            record[field] = sum(r[field] for r in rows)
        result.append(record)
    return result


def _groups(records, key_fields):
    groups = collections.defaultdict(list)
    for row in records:
        groups[tuple(row[k] for k in key_fields)].append(row)
    return groups


def main():
    all_processes, all_mappings, evidence = [], [], []
    for index in range(1, 4):
        raw, blocks = read_blocks(OUT / f"snapshot-{index}.txt.gz")
        pids, processes, mappings, exclusions = process_snapshot(blocks, index)
        all_processes.extend(processes)
        all_mappings.extend(mappings)
        sys_mem, sys_swaps = blocks[("system", "meminfo")], blocks[("system", "swaps")]
        if sys_mem[1] or sys_swaps[1]:
            raise RuntimeError("system meminfo or swaps missing")
        mem = {k: int(v) for k, v in INTEGER.findall(sys_mem[0])}
        aggregate = {k: sum(p[k] for p in processes) for k in
                     ("pss_kib", "private_dirty_kib", "shared_clean_kib", "code_rss_kib", "swap_pss_kib")}
        evidence.append(dict(snapshot=index, proc_entries=len(pids), valid_userspace_processes=len(processes),
                             exclusions=dict(exclusions), file_mappings=len(mappings),
                             mem_available_kib=mem.get("MemAvailable"), mem_total_kib=mem.get("MemTotal"),
                             swap_used_kib=mem.get("SwapTotal", 0)-mem.get("SwapFree", 0),
                             process_aggregate=aggregate,
                             swaps=sys_swaps[0].strip().splitlines()))
    cohorts = _groups(all_processes, ("pid", "starttime"))
    stable = [rows for rows in cohorts.values() if {r["snapshot"] for r in rows} == {1, 2, 3}]
    for item in evidence:
        index = item["snapshot"]
        item["stable_cohort_processes"] = len(stable)
        item["stable_cohort_aggregate"] = {
            field: sum(next(r[field] for r in rows if r["snapshot"] == index) for rows in stable)
            for field in ("pss_kib", "private_dirty_kib", "shared_clean_kib", "code_rss_kib", "swap_pss_kib")}
    files = grouped(all_mappings, ("snapshot", "dev", "inode", "path"))
    csv_write(OUT / "process-snapshots.local.csv", all_processes)
    csv_write(OUT / "file-mapping-snapshots.local.csv", files)
    # Three independent snapshots, retaining identity by path+device/inode.
    stable = _groups(files, ("dev", "inode", "path"))
    hotspots = []
    for (dev, inode, path), rows in stable.items():
        if len({r["snapshot"] for r in rows}) < 3:
            continue
        item = dict(dev=dev, inode=inode, path=path,
                    mapped_processes_max=max(r["mapped_processes"] for r in rows))
        for field in ("pss_kib", "rss_kib", "private_dirty_kib", "shared_clean_kib", "code_rss_kib", "swap_pss_kib"):
            item[field+"_median"] = statistics.median(r[field] for r in rows)
            item[field+"_range"] = max(r[field] for r in rows)-min(r[field] for r in rows)
        hotspots.append(item)
    hotspots.sort(key=lambda x: x["pss_kib_median"], reverse=True)
    csv_write(OUT / "file-hotspots.local.csv", hotspots)
    (OUT / "aggregate.json").write_text(json.dumps(dict(snapshots=evidence,
                             stable_file_mappings=len(hotspots),
                             total_unique_file_paths=len({r["path"] for r in all_mappings})), indent=2) + "\n")
    print(json.dumps(dict(snapshots=evidence, top_file_paths=[(x["path"], x["pss_kib_median"]) for x in hotspots[:15]]), indent=2))


if __name__ == "__main__":
    main()
