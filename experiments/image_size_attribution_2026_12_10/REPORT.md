# D7: Baseline 1247737 rootfs ELF size attribution

**Status: PASS for the bounded read-only census.** This is static screening evidence, not measured saving or PSS. The D4-verified 2,837 primary rootfs ELF, totaling **636,320,284 bytes**, were read from the isolated local rootfs tree and checked against each inventory SHA-256. Hardlink aliases were counted once; the separate `system-data.img` ELF is outside scope. The [generic script](../r2_2026_12_10/image_size_attribution.py) made no link, build, mount, device or system change. Raw per-ELF records remain local (SHA-256 `b0796a261370d7ba22625efacebf5815f58ae505ed4b6ba187eafa0ec5c636b5`).

## Section and package attribution

| Section | Total bytes |
|---|---:|
| `.text` | 370,472,578 |
| `.rodata` | 101,037,072 |
| `.dynstr` | 50,476,329 |
| `.rel.dyn` | 20,897,272 |
| `.dynsym` | 13,661,632 |
| `.data.rel.ro` | 12,041,332 |
| `.ARM.exidx` | 11,896,248 |
| `.ARM.extab` | 10,960,474 |
| `.plt` | 7,212,552 |
| `.gnu.hash` | 3,958,664 |

The full [120-section table](all-sections.csv), [Top 20](top-sections.csv) and [Top 30 packages](top-packages.csv) preserve the detailed ranking. The all-section table separates file-backed section bytes from `SHT_NOBITS` virtual bytes; `.bss` contributes 55,790,288 virtual bytes, and all NOBITS sections contribute 64,019,557 virtual bytes, neither stored as section content in the file. Other selected file-backed totals: `.gnu.version` 1,707,496 B, `.gnu.version_r` 463,792 B, `.gnu.version_d` 27,636 B, `.got` 835,456 B and `.got.plt` 1,576,612 B. The sum of file-backed section sizes was 628,622,160 B, leaving 7,698,124 B of ELF file bytes outside those sections (headers, section table, alignment and other gaps); this difference is an accounting remainder, not an optimization claim. `.dynsym + .dynstr` is **64,137,961 B**, about 10.08% of all rootfs ELF bytes.

Largest package groups by ELF bytes include `chromium-efl` 157,437,332 B, `libgrpc` 24,201,620 B, `coreclr` 22,062,820 B and `openusd` 19,372,204 B. Eleven ELF totaling 25,360,112 B have unknown package ownership in the saved inventory, so package ranking is incomplete for those files.

## Symbol and duplicate-code screens

Across 2,347 DSOs with dynamic FUNC/OBJECT exports, **496,511 exported entries** had no same-name undefined dynamic symbol in any scanned rootfs ELF. Their `.dynsym` entry sizes plus name-string lengths sum to **48,589,630 B**; `st_size` sums to 119,383,340 B. Both are screening totals with aliases/overlaps and unresolved external consumers. They do **not** mean those exports are unused or can be hidden: `dlopen`/`dlsym`, plugins, SDK consumers, symbol versions and non-rootfs files are invisible to this test. [Top 30](no-direct-consumer-exports.csv) starts with `libgrpc.so.51.0.0` (23,893 such exports, 3,932,452 B metadata proxy), `libfst.so.8` (17,959; 3,037,987 B) and `libgrpc_unsecure.so.51.0.0` (16,438; 2,962,640 B).

For DSO pairs, the [≥500-overlap table](overlap-dso-pairs.csv) compares **defined, exported same-name FUNC/OBJECT symbols**; its size proxy sums `min(st_size)` per shared name/type. It does not compare machine-code bytes or prove safe deduplication. There are 66 listed pairs. Required cases:

| DSO pair | Shared exported name/type | `min(st_size)` sum, screening proxy |
|---|---:|---:|
| TFLite inference engine / nnstreamer TFLite filter | 9,118 | 4,644,312 B |
| gRPC secure / unsecure, 51.0.0 | 16,615 | 2,044,011 B |
| OpenBLAS OpenMP / pthreads | 6,677 | 8,888,380 B |

The TFLite pair belongs to two separate packages and has near-equal ~6.30 MB `.text` sections; it is a strong source-level deduplication investigation candidate. The gRPC variants are in the same package; the OpenBLAS variants are separate runtime-flavor packages. None can be counted as a verified size saving without matching implementations and packaging/consumer analysis. Pair estimates overlap with each other and must not be summed.

## ARM mode and PT_LOAD pages

The [ARM-mode Top 20](arm-exported-functions.csv) classifies exported nonzero-size FUNC symbols by the low bit of `st_value` and deduplicates equal address/size within each ELF. OpenBLAS OpenMP and pthreads lead with 8,903,044 B and 8,898,816 B of ARM-mode **exported function-size proxy**. The TFLite pair has ~4.52 MB each. This is not a census of every instruction in `.text`; local, hidden, zero-size and aliased functions can change the true ratio. Any Thumb conversion proposal needs ISA, ABI, EHABI and performance checks.

Adding `ceil(p_filesz/4096)*4096 − p_filesz` per PT_LOAD gives **26,991,998 B** of segment-end page-rounding *upper-bound proxy*; 937 ELF smaller than 16 KiB contribute 10,029,898 B. The PT_LOAD-count distribution is 2,127 ELF with four loads, 707 with two, one with three, and two separate-debug copies with no counted runtime loads. Positive file gaps between adjacent PT_LOAD segments sum to **1,080,442 B**. Adjacent mappings can share or overlap pages; these page-rounding totals are neither actual extra image bytes nor measured resident memory. Reducing segments may alter RELRO/W^X/security and is not recommended from this screen alone.

## Candidate directions, ranked by static screening pool

| Direction and targets | Static pool or proxy | Evidence | Main gate |
|---|---:|---|---|
| Visibility/symbol metadata, especially gRPC, FST, V8, USD | 64,137,961 B total `.dynsym + .dynstr`; 48,589,630 B metadata proxy with no rootfs direct importer | Dynamic symbol census | SDK, plugins, `dlsym`, symbol versions and ABI; cannot hide globally from this evidence |
| Segment/page-layout investigation, especially small ELF | 26,991,998 B page-rounding proxy, **not file bytes** | PT_LOAD metadata | Shared page overlap, RELRO/W^X, runtime mapping and file-size delta |
| OpenBLAS runtime flavor rationalization | 8,888,380 B shared-name `st_size` proxy | 6,677 shared exported names | Flavor coexistence, threading semantics, package consumers, code-byte identity |
| TFLite code placement across inference-engine and nnstreamer | 4,644,312 B shared-name proxy | 9,118 shared exported names, separate packages | Different builds/versions, hidden APIs and ownership; compare actual code/input archives |
| gRPC secure/unsecure code/metadata review | 2,044,011 B shared-name proxy | 16,615 shared exported names | Separate ABI/security semantics and runtime dependencies |
| Inter-PT_LOAD file gap review | 1,080,442 B file-gap proxy | Segment headers | Alignment, RELRO, hardening, linker scripts |

These figures use different accounting domains and cannot be added into one projected image benefit. A subsequent owner review should first prove source/build identity, consumer contracts and byte-identical candidate code before a controlled A/B. No product optimization or memory/performance claim follows from D7 alone.
