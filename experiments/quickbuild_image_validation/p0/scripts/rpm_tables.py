import csv
import pathlib

out = pathlib.Path(__file__).resolve().parents[1]
lines = ['# RPM archive size TOP 30', '', 'Same package names only. Byte changes include compression and RPM metadata; snapshots differ.', '']
for label in ('icf', 'relr'):
    with (out / f'{label}-rpm-pairs.csv').open(newline='') as f:
        rows = list(csv.DictReader(f))
    lines += [f'## {label.upper()} against baseline', '']
    for heading, reverse in [('Reduction', False), ('Increase', True)]:
        ordered = sorted(rows, key=lambda r: int(r['delta_bytes']), reverse=reverse)
        ordered = [r for r in ordered if (int(r['delta_bytes']) > 0 if reverse else int(r['delta_bytes']) < 0)][:30]
        lines += [f'### {heading}', '', '| RPM | Baseline NEVR | Candidate NEVR | Δ bytes | Same source |',
                  '|---|---|---|---:|---|']
        for r in ordered:
            lines += [f"| {r['name']} | {r['baseline_version']} | {r['candidate_version']} | {r['delta_bytes']} | {r['same_source']} |"]
        lines.append('')
(out / 'rpm-top30.md').write_text('\n'.join(lines))
