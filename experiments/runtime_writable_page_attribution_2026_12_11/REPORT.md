# R6 L2 — writable-page attribution in 30 installed ARM ELF files

**Status: PASS for bounded attribution; evidence E4 for saved smaps, E3 for copied ELF layout.** This is a three-snapshot idle observation, not an A/B optimization result. Copied ELF identities match the RT2c manifest; no device was contacted in this task.

## Measured VMA attribution

The table reports KiB summed over the 30 selected files and all valid processes **within each snapshot**. It does not sum three snapshots. The numbers are VMA metrics, not page-layout savings. `bss_anon_exact` is an adjacent anonymous VMA whose length exactly matches the ELF writable-load extension; it is an inference, not kernel provenance.

| Category | Private Dirty snapshots 1/2/3 | Shared Dirty snapshots 1/2/3 | Private Clean snapshots 1/2/3 |
|---|---:|---:|---:|
| GNU_RELRO file VMA | 11,984 / 11,964 / 11,984 | 1,404 / 1,404 / 1,404 | 16 / 16 / 16 |
| File-backed RW data VMA | 5,524 / 5,512 / 5,524 | 260 / 260 / 260 | 0 / 0 / 0 |
| Exact adjacent anonymous BSS candidate | 1,080 / 1,064 / 1,080 | 24 / 24 / 24 | 0 / 0 / 0 |

The 30 ELF files yielded 6,819 attributable file VMAs and 497 exact adjacent anonymous BSS candidates across three snapshots. Another 306 adjacent anonymous VMAs had incompatible lengths and remain **UNKNOWN**. The G0 validity parser excluded 458 kernel/empty-map entries and 8 failed process reads across snapshots; no PID reuse or mapping drift was accepted. `other` currently has no measured dirty file VMA for these files, but unassigned anonymous memory remains outside the three categories.

Parent-chain classification for these attributed VMAs gives the following per-snapshot Private Dirty / Shared Dirty KiB: launchpad descendants 2,964 / 1,688; launchpad itself 396 / 0; systemd-parented descendants 15,004 / 0 (snapshot 2: 14,956 / 0); systemd itself 224 / 0. The nonzero Shared Dirty in launchpad descendants is direct evidence that some relocated pages are shared after fork. `systemd-parented` means a parent chain reaching a process named `systemd`; saved cgroup data did not permit exact service-unit attribution. Parent chains do not prove how the dynamic loader initialized each process.

## ELF layout and upper bound

The [layout CSV](elf-layout.csv) records byte sizes and unique virtual pages for `.data.rel.ro`, `.dynamic`, `.got`, `.got.plt`, `.data`, and `.bss`. Its `writable_pages` is a union across all writable PT_LOAD ranges. `min_writable_pages_bytes_only` rounds the **total** `SHF_ALLOC|SHF_WRITE` section bytes once; this is a strict capacity lower bound that ignores alignment, relocation ordering, ABI, and protection boundaries. All 30 GNU_RELRO ends were page aligned, so measured `relro_end_padding_bytes` is zero.

Across 30 ELF files, the static writable PT_LOAD union is 294 pages; the bytes-only minimum is 265 pages. Thus **at most 29 virtual pages** could be removed in an unconstrained packing model. Weighting each file's maximum theoretical pages by its RT2c idle mapped-process count gives 1,048 page-process incidences (4,192 KiB of address-space exposure), **not measured PSS or reclaimable RAM**. This is deliberately loose: GNU_RELRO boundaries, symbol alignment, BSS placement, and other requirements reduce what is actually feasible. The measured Private Dirty includes relocation writes and ordinary writable state; removing a layout page does not automatically remove a resident dirty page.

The highest Private Dirty file-mapping costs (median over three snapshots, KiB) are `libcrypto.so.3` 2,112; `libstdc++.so.6.0.33` 1,356; `libgallium-24.3.4.so` 1,232; `libc.so.6` 1,100; `libxml2.so.16.1.1` 936. For `libcrypto.so.3`, the bytes-only gap is one page, far smaller than its measured Private Dirty cost; the latter is **not** evidence of a large section-layout opportunity. See [VMA CSV](vma-attribution.csv) for per-snapshot path, category and parent-chain totals. Both CSVs omit PIDs and raw `/proc` content.

## Lever assessment

| Lever | Bounded opportunity | Cost or precondition |
|---|---|---|
| Compact writable section layout | Bytes-only ceiling of 29 static pages across these 30 ELF files; 1,048 idle page-process incidences as a loose virtual exposure bound | Must preserve GNU_RELRO, BIND_NOW, W^X, ABI and relocation semantics; 0 RELRO end-padding bytes here |
| Cluster relocation targets | No page saving established by this VMA-only analysis | Requires exact relocation-offset and input-section map comparison; relocating a writable target may affect ABI |
| Share pre-relocated pages across fork | 1,688 KiB Shared Dirty already observed in launchpad descendants per snapshot | Launch model and loader behavior are component-dependent; no claim of additional savings |
| Remove unneeded resident DSO dependencies | Bound is the measured attributable file-mapping cost of a **particular** DSO/process cohort, never the sum of all candidate costs | Requires DT_NEEDED and runtime consumer testing; cannot remove implicit constructors or plugin loads blindly |
| Disable GNU_RELRO | **Unacceptable** | Would lower security hardening; excluded from candidates |

## Reproduction and evidence

Run `analyze.py` with `--manifest`, `--files-dir`, `--snapshots-dir`, `--g0-analyzer`, and `--output-dir` pointing to local saved RT2c inputs and the existing G0 parser. The script checks every copied ELF SHA before parsing. Snapshot gzip SHA-256 values: `36c4937f70471126b98f130e1b90e225d0895b40f2397ab9702c110452e6b1f3`, `6c33aa6affce47b26bd46d265a2daaa12028d96390ffc4498140ab30ce007965`, `159451526c6a0d25c82c1c7701dcf9bd4864b4346b2292d013c8295b583a7bfd`. Raw snapshots and copied binaries remain local.

## Gate interpretation and next step

The task asks to attribute `.bss` anonymous extension from saved smaps. Adjacent anonymous VMAs can merge with other mappings; only exact-size cases are labeled as candidates, and mismatches are UNKNOWN. This preserves the task's intent without inventing provenance. **Correction after L3 precheck:** an earlier split RELRO/non-RELRO rounding estimate (286 pages) was not a valid lower bound, because an alignment option can move a BSS tail into file-backed page slack. The published script and CSV now use the total writable-section byte bound (265 pages). L3 must still test any candidate against exact R0 replay and unchanged protection of writable sections.

Suggested matrix update: retain VMA attribution as an observed hotspot map, and list section-layout savings as a small theoretical bound requiring exact relink and runtime validation.
