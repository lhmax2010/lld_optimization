"""Parse LLD's ELF map and measure its observable placement."""

import re
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import groupby


@dataclass
class MapSection:
    row: int
    output_row: int
    output: str
    input: str
    address: int
    size: int
    alignment: int
    symbols: list = field(default_factory=list)


MAP_ROW = re.compile(r"^\s*([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+(\d+)( +)(\S.*)?$")


def parse_map(text):
    lines = text.splitlines()
    if not lines or lines[0].split() != ["VMA", "LMA", "Size", "Align", "Out", "In", "Symbol"]:
        raise ValueError("Unsupported map header (expected LLD ELF map)")
    sections = {}
    output_row, output, current = 0, "", None
    for number, line in enumerate(lines[1:], 2):
        if line.strip() == "Cross Reference Table":
            break
        m = MAP_ROW.fullmatch(line)
        if not m:
            if not line.strip():
                continue
            raise ValueError(f"Unsupported LLD map row {number}")
        addr, _, size = (int(m[i], 16) for i in range(1, 4))
        indent, label = len(m[5]), m[6]
        if label is None:
            # ELF LLD prints ASSERT with an empty commandString and an optional eight-space indent.
            if size != 0 or m[4] != "1" or indent not in (1, 9):
                raise ValueError(f"Unsupported LLD map row {number}")
            current = None
            continue
        if indent == 1:
            output_row, output, current = number, label, None
        elif indent == 9 and output_row and ":(" in label and label.endswith(")"):
            current = MapSection(number, output_row, output, label, addr, size, int(m[4]))
            sections[number] = current
        elif indent == 17 and current is not None:
            current.symbols.append((label, addr, number))
        elif indent != 17:
            current = None
        # Linker-script assignments and synthetic padding are not input sections.
    return sections


def parse_icf(text, sections):
    """Use actual ICF diagnostic groups and unique live map representatives."""
    by_label = defaultdict(list)
    for item in sections.values():
        by_label[item.input].append(item.row)
    folds = defaultdict(list)
    representative = None
    for line in text.splitlines():
        if line.startswith("selected section "):
            rows = by_label[line.removeprefix("selected section ")]
            representative = rows[0] if len(rows) == 1 else None
        elif line.startswith("  removing identical section ") and representative is not None:
            folds[representative].append(line.removeprefix("  removing identical section "))
        else:
            representative = None
    return folds


def combine_ranges(ranges):
    merged = []
    for start, end in sorted(set(ranges)):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(merged[-1][1], end)
        else:
            merged.append((start, end))
    return merged


def page_count(ranges, page_size):
    pages = combine_ranges((start // page_size, (end - 1) // page_size + 1)
                           for start, end in ranges if start < end)
    return sum(end - start for start, end in pages)


def footprint(elf, ranges):
    ranges = combine_ranges(ranges)
    files = []
    backed = []
    for start, end in ranges:
        files.extend(elf.file_ranges(start, end))
        for address, _, length in elf.exec_segments:
            low, high = max(start, address), min(end, address + length)
            if low < high:
                backed.append((low, high))
    complete = combine_ranges(backed) == ranges
    return {
        "evidence": "DERIVED",
        "virtual_bytes": sum(end - start for start, end in ranges),
        "file_mapping_complete": complete,
        "sizes": {str(size): {"va_pages": page_count(ranges, size),
                              "file_pages": page_count(files, size) if complete else None,
                              "known_file_pages": page_count(files, size)}
                  for size in (4096, 65536)},
    }


def pair_counts(ranked):
    """Count only distinct-rank, distinct-address comparisons in one ISD."""
    ranked = sorted(ranked)
    addresses = sorted({address for _, address in ranked})
    tree = [0] * (len(addresses) + 1)

    def prefix(stop):
        total = 0
        while stop:
            total += tree[stop]
            stop -= stop & -stop
        return total

    result = dict(comparable=0, inversions=0, address_ties=0, rank_ties=0)
    seen = 0
    for _, entries in groupby(ranked, key=lambda entry: entry[0]):
        indices = [bisect_left(addresses, address) for _, address in entries]
        result["rank_ties"] += len(indices) * (len(indices) - 1) // 2
        for index in indices:
            before = prefix(index)
            through = prefix(index + 1)
            result["address_ties"] += through - before
            result["comparable"] += seen - through + before
            result["inversions"] += seen - through
        for index in indices:
            i = index + 1
            while i < len(tree):
                tree[i] += 1
                i += i & -i
        seen += len(indices)
    return result


def compliance(ranked_sections, evidence, map_sections):
    groups = defaultdict(list)
    references = defaultdict(set)
    counts = Counter()
    for row, rank in ranked_sections.items():
        if row not in evidence:
            counts["unknown_isd_sections"] += 1
            continue
        tag, level, reference = evidence[row]
        section = map_sections[row]
        key = section.output_row, section.output, tag, level
        groups[key].append((rank, section.address))
        references[key].add(reference)
    rows = []
    totals = Counter(comparable=0, inversions=0, address_ties=0, rank_ties=0)
    for key, entries in sorted(groups.items()):
        output_row, output, tag, level = key
        pairs = pair_counts(entries)
        rows.append(dict(output=output, output_map_row=output_row, isd=tag, evidence=level,
                         references=sorted(references[key]), sections=len(entries), **pairs))
        totals.update(pairs)
    # Pairs across confirmed ISDs, or involving unknown membership, are excluded.
    known = sum(len(group) for group in groups.values())
    comparable_with_ties = sum(len(group) * (len(group) - 1) // 2 for group in groups.values())
    return dict(
        totals, groups=rows, unknown_isd_sections=counts["unknown_isd_sections"],
        cross_isd_pairs=known * (known - 1) // 2 - comparable_with_ties,
        inversion_rate=(totals["inversions"] / totals["comparable"] if totals["comparable"] else None),
        status=("UNKNOWN" if counts["unknown_isd_sections"] else
                "MEASURED" if totals["comparable"] else "NOT_APPLICABLE"),
    )
