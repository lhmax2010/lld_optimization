# RT1 — saved Idle memory split and LLVM/LLD levers

**Status: PARTIAL. Evidence: E3 for saved device smaps aggregates; E2 for exploratory image A/B; E1 for static lever hypotheses.** The requested offline split and Top 20 ranking are complete. Causal attribution of most dirty pages is limited by device ELF SHA mismatch or absent symbols. No device was contacted.

## Scope and arithmetic

The input is the three saved G0 Idle snapshots from **2026-12-03**, image `tizen-unified-toolchain_20261127.023012_tizen-headed-armv7l`, ARMv7l/4 KiB. The [offline script](analyze_rt1.py) reuses the original G0 parser's PID+starttime, maps/smaps and missing-field gates, then intersects the same **51 valid processes** across all three rounds. Raw snapshot hashes are in [summary.json](summary.json); raw `/proc` content remains local. This G0 image is **not** the later QuickBuild 1247737 Baseline or 1245047 RELR Candidate.

The categories below use **round 2**, whose 270,484 KiB stable-cohort PSS is the median of 270,157 / 270,484 / 270,736 KiB. ELF membership uses executable mappings or DSO file names, with all VMAs for each identified path grouped together. This is a path-level classification, not a proof of every file's SHA. `ELF dirty` is its `Private_Dirty` contribution, capped at each VMA's PSS; `ELF other` is the remaining ELF VMA PSS and includes clean/private and shared portions. The residual is the recorded difference between integer VMA PSS and process `smaps_rollup`; it is **not** assigned to any memory source.

| Exclusive PSS category | KiB | Share of cohort PSS |
|---|---:|---:|
| ELF file mappings, Private Dirty contribution | 44,276 | 16.37% |
| ELF file mappings, remaining PSS | 86,934 | 32.14% |
| Anonymous VMAs, including heap/stack/JIT | 119,276 | 44.10% |
| Other files, device/GPU and pseudo-file VMAs | 18,643 | 6.89% |
| VMA/rollup rounding or non-atomic residual | 1,355 | 0.50% |
| **Stable cohort rollup PSS** | **270,484** | **100%** |

ELF total PSS is **131,210 KiB** (48.51%). Separately, ELF mapping `Shared_Clean` observations sum to **223,912 KiB**, and executable-mapping RSS observations to **267,268 KiB**. These two are repeated per process, are **not additive PSS categories**, and are not unique physical pages. The three round-by-round values are retained in [cohort split](cohort-pss-split.csv). The previously estimated Top 30 ELF sum is confirmed at **78,094 KiB PSS** and **16,832 KiB Private Dirty**, summed across G0's stable file identities; those are subsets of the above cohort and must not be added again.

## Private Dirty source checks

[Top 20 CSV](private-dirty-top20.csv) orders files by measured G0 Private Dirty and records device SHA, exact inventory SHA status, static section sizes when available, relative relocation count, relocated RELRO pages and observed RELRO-overlap VMA dirtiness. Only **5/20** have an exact device/inventory SHA match. Three of those also have the saved D1 relocation/RELRO-page audit. For the other **17/20**, the causal class remains `UNKNOWN` rather than borrowing a mismatched image's section sizes.

| Target | G0 Private Dirty | Exact static match | Evidence and interpretation |
|---|---:|---|---|
| Chromium impl | 5,808 KiB | Yes | 933,184 relative relocations; 1,262 relocated RELRO pages; RELRO-overlap VMA Private Dirty 5,048 KiB. Relocation-associated cost is strongly indicated, but individual dirty-page causes are not proven. |
| libcrypto.so.3 | 2,508 KiB | No | Device SHA differs from the retained static ELF; `.data`/`.bss` versus relocation split is UNKNOWN. |
| libstdc++ | 1,180 KiB across 45 mapping processes | No | Device SHA differs. Shared mapping does not multiply PSS; exact relocation/section attribution UNKNOWN. |
| libc.so.6 | 592 KiB across 54 processes | No | Device SHA differs; exact attribution UNKNOWN. |
| V8 | 320 KiB | Yes | 59 relocated RELRO pages; RELRO-overlap VMA Private Dirty 236 KiB. |
| Node | 172 KiB | Yes | 39 relocated RELRO pages; RELRO-overlap VMA Private Dirty 156 KiB. |

`RELRO-overlap VMA` contains pages beyond the exact relocated targets; it is an observed proxy, **not** a direct count of pages that an optimizer could reclaim. The 4 KiB page counts above cannot be converted into forecast PSS savings. No Top 20 ELF had enough matched source-level evidence to assert that `.data`/`.bss` alone dominated its measured Private Dirty.

## Existing RELR image A/B, kept separate from G0

The saved 49-process A1/RELR/A2 cohort on QuickBuild 1247737 / 1245047 has median PSS **214,861 / 213,811 / 212,029 KiB**. RELR−A1 is **−1,050 KiB**, whereas RELR−A2 is **+1,782 KiB**. Private Dirty is **172,564 / 174,176 / 172,024 KiB** and Shared Clean mapping observations are **155,652 / 153,232 / 141,496 KiB**. The first RELR capture reported −3,288 KiB PSS and −6,256 KiB Shared Clean, but its subsequent retest/reboot and display state showed material drift; the A2 Baseline itself moved −2,832 KiB PSS from A1. **System PSS improvement: only for exploratory reference, not a usable causal result.** The saved geocoding/LWE local mapping reductions were repeated with Private Dirty unchanged; those are workload-specific and do not resolve system-wide attribution. Source: the saved display-connected Baseline, RELR retest and A2 reports in `experiments/quickbuild_image_validation/matched_baseline_1247737/`.

## Measured-cost order and potential levers

| G0 cost exposed | Measured scale | Possible LLVM/LLD lever | Boundary / next measurement |
|---|---:|---|---|
| Anonymous VMAs | 119,276 KiB PSS | No general LLD reduction; application/runtime heap and JIT owners | Do not relabel heap as code savings. |
| ELF clean/non-dirty mappings | 86,934 KiB PSS; 267,268 KiB code RSS observations | Safe ICF with EHABI correctness, targeted code size, shared helper, hot/cold layout | Measure per-file resident PSS/RSS on matched images; code RSS double-counts shared pages. |
| ELF Private Dirty | 44,276 KiB PSS; Chromium impl 5,808 KiB | Reduce relocation-bearing writable data by visibility or component-level relative data; test read-only layout | Existing RELR packs metadata but does not remove target writes; exact symbols and same-SHA map required. |
| Other files/device/GPU | 18,643 KiB PSS | Primarily driver, cache and application owners | No proven LLD lever. |

Orderfile is outside this batch and is not developed here. The priority is **measurement priority**, not predicted savings. For a future matched image test, target Chromium impl's mapped PSS/dirty pages, CoreCLR/JIT and code residency, with same image/source and business state. Do not sum static bytes, G0 costs and A/B differences. RT2 remains paused.
