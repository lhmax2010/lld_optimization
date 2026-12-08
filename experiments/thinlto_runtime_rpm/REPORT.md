# ThinLTO ARMv7l RPM performance candidate experiment

**Date:** 2026-12-08. **Scope:** three paired package builds and local functional checks. **Device performance:** NOT_TESTED. **QuickBuild/global enablement:** NOT_STARTED.

## Decision

The local Clang/LLD ThinLTO path is operational for libpng, json-c, and libwebp. All six RPM builds passed, and diagnostic relinks generated real ThinLTO index and backend cache objects. The packaged ELF exports, SONAME, DT_NEEDED, ARM attributes, and checked load-security properties match within each pair. QEMU functional checks passed. ThinLTO increased all three main RPMs; libpng and libwebp also increased `.text`. **No package has demonstrated a real-device performance gain yet.** Keep this work package-scoped and proceed only to a bounded ARM device pilot; do not enable ThinLTO globally or launch an image QuickBuild on these data.

## Selection and reproducibility

The three selected packages offer independent CPU-heavy workloads and multiple translation units: PNG encode/decode, JSON parsing, and WebP lossless encode/decode. Source RPMs match the official snapshot SHA-256 values in [`inputs/source-identities.json`](inputs/source-identities.json): Unified `20261203.094314` for libpng/json-c and Base `20261203.022926` for libwebp. The paired builds use copies of each original source/spec and one read-only, 441-package ARMv7l GBS root. Its RPM NEVRA manifest is [`analysis/buildroot-nevra.txt`](analysis/buildroot-nevra.txt), SHA-256 `b2123f5015c2acbea7f9f68c1a10bd1c3293e32d6e6db47c73e8cb395401a996`; RPM DB `Packages` SHA-256 is `4f58abf5c174c8c4ee44b99d65c4c2b08c687beef001740ccf814cc9e5a92956`.

The root's actual x86 cross executables are Clang 22.1.8 (`796d9c4650490199a50af32f3f1d56aa5e37f5516b6c6f959d4995dcd016325f`) and LLD 22.1.8 (`9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405`). Actual `execve` logs show Clang invoking `/usr/bin/ld.lld`, mapped read-only to that exact LLD. No GNU ld/gold link was used in the checked targets.

The common spec switch adds `-Wl,--thinlto-jobs=1` to both sides; Candidate alone adds `-flto=thin` to `CFLAGS`, `CXXFLAGS`, and `LDFLAGS`. Original optimization and hardening flags remain. libpng and json-c compile at `-Os`; libwebp's CMake Release command has a later `-O3` after the package `-Os`, identically in both variants. The [`spec-switch.diff`](runs/libpng/spec-switch.diff) files show each pair's common changes. Since this host currently lacks the ARM binfmt registration used in earlier work, the root's existing x86 cross tools were mounted inside rootless Bubblewrap; no host setting was changed. libpng CMake would otherwise misdetect the x86 controller and omit ARM NEON sources, so a common two-line CMake toolchain file pins `CMAKE_SYSTEM_PROCESSOR=armv7l` for both sides. This is a build-environment correction, not an A/B variable. Source/spec originals are intact.

zlib was screened out because its RPM publishes `libz.a`; keeping public archives native is an existing constraint. libjpeg-turbo was screened out because this existing root lacks its `yasm` BuildRequires. No fourth package was fabricated or built with substituted dependencies.

## Actual paired build and size results

Main RPM and largest library ELF, in bytes. The ELF file column includes non-loaded data such as debug sections; PT_LOAD is listed separately. A positive delta means growth.

| Package | Main RPM A → B (Δ) | Main ELF A → B (Δ) | `.text` A → B (Δ) | PT_LOAD filesz A → B (Δ) |
|---|---:|---:|---:|---:|
| libpng 1.6.44 | 247,944 → 289,896 (+41,952; +16.92%) | 688,548 → 978,880 (+290,332) | 91,812 → 97,516 (+5,704; +6.21%) | 127,440 → 132,152 (+4,712) |
| json-c 0.18 | 77,408 → 82,280 (+4,872; +6.29%) | 205,544 → 224,772 (+19,228) | 22,156 → 22,108 (−48; −0.22%) | 40,568 → 40,652 (+84) |
| libwebp 1.4.0 | 827,076 → 999,920 (+172,844; +20.90%) | 2,109,788 → 2,601,588 (+491,800) | 293,024 → 342,824 (+49,800; +17.00%) | 329,644 → 376,992 (+47,348) |

libwebp also has subsidiary DSOs and a tools RPM; all paired ELF rows, including decreases, are in [`elf-comparison.csv`](analysis/elf-comparison.csv). The libwebp tools RPM changed 185,200 → 188,824 bytes (+3,624). These are **package results**, not image compression, PSS, or performance results.

| Package | Baseline / Candidate build elapsed | Sampled peak process-tree RSS sum | ThinLTO index | Backend cache objects |
|---|---:|---:|---:|---:|
| libpng | 8.17 / 11.55 s | 161.8 / 181.7 MiB | 1 | 18 |
| json-c | 22.98 / 16.30 s | 163.7 / 176.9 MiB | 1 | 14 |
| libwebp | 27.66 / 27.00 s | 164.5 / 181.2 MiB | 1 | 110 |

These are single serial builds, not controlled build-time statistics. RSS is a 100 ms sampled **sum** across the process tree, so shared pages can be counted more than once and short peaks missed. It is not a precise peak-RSS measurement. Candidate `.o` files are LLVM IR bitcode; diagnostic relinks of the frozen objects created `.index.bc` and `llvmcache-*` native backend objects. The diagnostic `--save-temps`/cache options did not enter the packaged RPM links. Complete build logs, link argv, diagnostic commands/results and hashes are retained under `runs/<package>/<variant>/`.

## Compatibility and local function

All 13 paired RPM ELF files have identical exported dynamic symbol identities (name/type/binding/visibility), SONAME, ordered DT_NEEDED, ARM build attributes, GNU_RELRO presence, executable-stack status, W+X load status, TEXTREL status, and PT_LOAD permission patterns. `readelf -u` decoded the ARM EHABI data for all paired shared libraries without parser errors. `.ARM.exidx` sizes can change due to code layout and optimization (main DSOs: libpng 2,584 → 2,336; json-c 1,032 → 920; libwebp 2,600 → 1,504 bytes). This **does not prove every unwind path semantically equivalent**; EHABI exception/stack-unwind regression remains UNKNOWN pending targeted tests. ABI checks are static and do not replace consumer-level compatibility testing.

The isolated ARM QEMU checks returned zero for both variants of libpng `pngtest`, json-c `test1`, and libwebp `cwebp` on deterministic input. Outputs/hashes matched within each pair. The separate native benchmark binaries also completed one correctness iteration for each side with equal checksums. All QEMU timing fields in [`qemu-correctness.json`](benchmark/qemu-correctness.json) are deliberately excluded from the performance assessment.

## Real ARM benchmark handoff

[`benchmark/README.md`](benchmark/README.md) describes the bounded, deterministic workloads. [`run_device.sh`](benchmark/run_device.sh) alternates ten ABBA/BAAB blocks (20 fresh timing processes per variant) and runs memory sampling separately (three per variant). It records latency, CPU user/system time, minor/major faults, load, temperature, available CPU frequency, and raw `smaps`/`maps`/`smaps_rollup`/status while the target is alive. [`analyze_device.py`](benchmark/analyze_device.py) validates counts, checksums, mapping identity, and PID start time before producing descriptive CSVs. Private baseline/Candidate library bundles and SHA-256 manifests are under `benchmark/bundles/`. The harness has not been run on a real device, so latency, throughput, PSS, code residency, Private Dirty, and memory side effects are **NOT_TESTED**. Pilot deployment must first verify device image, loader/libc, private execution path, permissions, and lack of competing work; it must not replace system libraries.

Priority for a device pilot: libwebp first for the clearest compute-heavy cross-unit opportunity, but its +20.90% RPM and +17.00% `.text` are significant costs; libpng second; json-c third as a near-text-neutral parser control. Stop a candidate if actual ARM CPU/latency does not materially improve, if code residency/Private Dirty regresses beyond the predeclared package budget, or if any functional, ABI, EHABI, or security gate fails. Do not trade a functional/security failure for speed. **QuickBuild readiness is BLOCKED** until a reproducible device gain and acceptable package size/memory cost are demonstrated.

## Evidence and statuses

- BUILD: **PASS** (6/6 paired RPM builds).
- THINLTO_BACKEND: **PASS** for the three checked main DSO links (index and backend cache).
- STATIC_ABI_SECURITY: **PASS** for the listed properties across 13 paired ELF files; complete consumer ABI **UNKNOWN**.
- LOCAL_FUNCTION: **PASS** for bounded QEMU smoke and deterministic benchmark correctness; full package functionality **NOT_TESTED**.
- EHABI_SEMANTIC_EQUIVALENCE: **UNKNOWN**.
- REAL_ARM_PERFORMANCE / MEMORY: **NOT_TESTED**.
- PLATFORM_ENABLEMENT: **BLOCKED** pending real ARM results and remaining compatibility gates.

No QuickBuild or device connection was made. No LLVM source, global RPM macro, existing GBS root, system setting, or other optimization variable was changed.
