# A1 — ARM/Thumb mode and residual ELF sections

**Status: PARTIAL. Evidence E1 for exact-hash ELF section census; E2 for the two saved build-command logs.** The non-ALLOC census covers all 2,837 frozen Baseline 1247737 rootfs ELF. ARM instruction-mode scale is only a dynamic-exported-function proxy because almost all delivered ELF are stripped. No build, relink, device, or package change was made.

## Gate interpretation and inputs

The task asks for full-image A32 code volume by source mechanism. Only **3/2,837** ELF retain `.symtab`, which normally carries ARM `$a`/`$t` mapping symbols. The frozen inventory has no per-instruction mode map or full matching source/build provenance. Therefore full A32 code bytes and the split between handwritten assembly and compiler `-marm` are **UNKNOWN**; treating exported FUNC sizes as all code would invent coverage. The [read-only script](census.py) instead reuses D7's low-bit function classification, deduplicates identical `(address,size)` within each ELF, and labels it an *export proxy*. Aliases with overlapping but unequal ranges can still double count. Section-table bytes are reported separately from non-ALLOC section payload; they are separate file ranges, but neither sum is an attainable file-size reduction without a controlled rewrite.

Each file was checked against its saved SHA-256 (**2,837/2,837**). The entire per-ELF raw table stays local (SHA-256 `3607ac62f897a2364ae19b077dd1cf2f987aa74df1e8dd484f5a1d92e7a077e6`). Public evidence includes [summary](summary.json), [Top 20 packages](top20-packages.csv), [Top 20 A32 export proxies](top20-arm-elf.csv), [Top 20 residual ELF](top20-residual-elf.csv), and [non-ALLOC section totals](nonalloc-sections.csv).

## Results

| Metric | Baseline rootfs |
|---|---:|
| ELF bytes, unique primary paths | 636,320,284 |
| `.text` section bytes | 370,472,578 |
| A32 exported FUNC `st_size` proxy | 41,424,468 |
| Thumb exported FUNC `st_size` proxy | 70,872,764 |
| Non-ALLOC, file-backed section payload | 5,444,042 |
| ELF section-header table bytes | 3,217,200 |
| ELF with `.symtab` | 3 |

Non-ALLOC payload is dominated by `.debug_info` **2,189,804 B**, `.shstrtab` **747,170 B**, `.debug_loc` **608,412 B**, `.debug_line` **563,025 B**, `.GCC.command.line` **376,151 B**, `.symtab` **358,688 B**, and `.strtab` **161,616 B**. `.gnu_debuglink` contributes **87,992 B**, `.ARM.attributes` **1,072 B**, `.comment` **915 B**. The `tizen-debug` package accounts for **4,187,174 B** of non-ALLOC plus section-table bytes, largely a debug copy; this should not be counted as a production library opportunity without checking package policy. Other prominent groups are `glibc-locale` (328,502 B), `toybox` (215,267 B) and `util-linux` (184,804 B). Some `.note.*` sections are ALLOC and were correctly excluded.

The two OpenBLAS variants lead the exported A32 proxy with about **8.9 MB each**; the TFLite pair follows at about **4.5 MB each**. Their low-bit mode evidence does not identify whether the instructions came from handwritten `.S` or compiler `-marm`. No matching OpenBLAS source package or complete build argv was established in this bounded review, so converting those bytes to Thumb-2 cannot be proposed as a quantified saving. Existing saved GStreamer and Dali3 `execve` logs contain **zero** occurrences of `-marm`, `--fix-cortex-a8`, or `-mfix-cortex-a8`; these are two package build records, not a whole-image flag census. Cortex-A8 fixup presence and cost across the delivered rootfs remain **UNKNOWN**.

## Decision and PM/HQ edit suggestions

Do not launch an ARM-to-Thumb conversion or link-fixup A/B from this evidence. The residual section census identifies concrete packaging/debug-policy review candidates, but stripping or removing section tables needs separate consumer/debug checks. Record A1 as **partial static accounting**: 5.44 MB non-ALLOC payload plus 3.22 MB section tables, 41.42 MB A32 export-size proxy, with all-code A32 scale and source attribution unknown. These are static file-byte categories, not PSS or additive optimization benefits. No matrix or HQ file was modified.
