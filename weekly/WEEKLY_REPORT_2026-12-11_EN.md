# Tizen LLVM/LLD Lightweighting Research Weekly Report (2026-12-07 to 12-11)

2026-12-11

This week we tracked 26 LLVM/LLD lightweighting schemes:
- 3 validated on a real device;
- 4 validated at package or prototype level;
- 1 validated at component level;
- 11 surveyed;
- 7 excluded or paused.

The validation platform is Tizen headed RPi4 (ARMv7l). The TV image has not yet been adapted to LLD, so none of these results is a TV product acceptance result.

> Charts use Mermaid and render directly on GitHub, GitLab or in editors with a Mermaid plugin. Each chart is followed by its data table.

## What Each Optimization Changes

For each effective scheme: the problem it solves, the concrete change (patch, compiler or linker option) and where the change lives. The measured effect of each is in the next section, "Overview of Effective Optimizations". All patches are kept in the research repository and are not submitted for formal review during the research phase.

### 1. Guarded RELR (downstream LLD patch)

- **Problem:** ARM32 shared libraries carry many relative relocations (`R_ARM_RELATIVE`), 8 bytes each in `.rel.dyn`. The RELR format compresses them into a bitmap, but only glibc loaders that support `DT_RELR` (glibc 2.36 and later) understand it, so adding `-z pack-relative-relocs` globally is a compatibility risk.
- **Change:** a guard in LLD. When linking an ARM32 shared library, LLD enables RELR automatically only if the `libc.so.6` among the link inputs defines the `GLIBC_ABI_DT_RELR` version, which proves the runtime loader supports RELR. Otherwise the output is unchanged. Executables are not covered yet. No package build script or compiler option changes.
- **Patch:** downstream LLD commit `3bf2e511`, ported to tizen_base (HEAD `d690b3a`); `check-lld` 2,557 tests, 0 failures.

### 2. Safe ICF (LLD enables `--icf=safe` by default)

- **Problem:** different functions often compile to identical machine code (template instances, thin wrappers), and each keeps its own copy after linking.
- **Change:** a Tizen downstream LLD patch in `lld/ELF/Driver.cpp` enables `--icf=safe` by default when its conditions hold. Safe mode folds only functions whose address is never taken (from the compiler's address-significance table `.llvm_addrsig`), so function-pointer comparisons keep their meaning.
- **Patch:** downstream LLD commit `96bcbbe6` (11 lines in `Driver.cpp`). The original ICF has an ARM32 exception-handling mis-merge bug and must be used together with the fix in item 3.

### 3. EHABI-aware ICF v2 (in-house LLD patch)

- **Problem it solves:**
  - On ARM32, exception unwind information is not part of a function's code; it lives in separate `.ARM.exidx` / `.ARM.extab` sections.
  - Upstream LLD's ICF compares only a function's code and its direct relocations, not this unwind information. So two functions with identical code but different catch clauses or cleanups are still merged into one, and only one of the two unwind tables survives. An exception thrown from the other function then takes the wrong handling path.
  - Dali3 has 77 such wrong merges, and a minimal C++ program reproduced the wrong catch result under QEMU. The latest LLVM main has the same bug.
- **Step 1, correctness fix** (`arm-ehabi-icf-correctness.patch`): never fold a function that references `.ARM.extab` (unwind information with a personality routine and LSDA); fold only functions whose unwind entry is CANTUNWIND or an identical inline descriptor. This is correct but too conservative: Dali3 keeps only 60.5% of the ICF gain.
- **v2** (`ehabi-icf-v2.patch`): for functions that reference `.ARM.extab`, also compare the extab bytes and every relocation in it (offset, type, target symbol, addend). Fold only if all are identical; encodings it cannot analyze still refuse folding.
- **Where:** only `lld/ELF/ICF.cpp` and the ARM lit tests.

### 4. Shared runtime helpers (in-house Clang option `-fshared-libgcc-helpers`)

- **Problem:** ARM32 lacks instructions for some operations, such as division, so the compiler calls `__aeabi_*` runtime helpers. Today every shared library copies these helpers from the static `libgcc.a`; across the image, 594 ELF duplicate about 735 KB.
- **Change:** in dynamic links, bind these helpers to the shared `libgcc_s.so.1` first instead of copying them.
  - Product form: a new Clang driver option, `-fshared-libgcc-helpers` (off by default). In ARM dynamic links it inserts `--push-state --as-needed -lgcc_s --pop-state` before the first driver-generated `-lgcc`.
  - Research package build of GStreamer: the same effect came from adding one `-L` to LDFLAGS that points at a private linker script, `INPUT(AS_NEEDED(/lib/libgcc_s.so.1) <libgcc.a>)`.
- **Patch:** `clang-shared-libgcc-helpers.patch`, touching only the driver option table, `AddLibgcc` in `CommonArgs.cpp`, and one lit test.

### 5. ARM hardware division (compiler option `-mhwdiv=thumb`)

- **Problem:** Tizen ARM builds use `-march=armv7-a`, which does not assume a division instruction, so every 32-bit division calls a software helper at about 60 ns each.
- **Change:** add `-mhwdiv=thumb` to the compiler flags so Thumb-2 code uses the `sdiv` / `udiv` instructions.
  - Other flags (`-march=armv7-a -mtune=cortex-a8 -mfpu=neon -mfloat-abi=softfp`) and the floating-point ABI stay the same.
  - In GStreamer Core, 39 calls to 32-bit division helpers became 34 `sdiv` and 5 `udiv` instructions.
  - 64-bit division has no instruction and still uses helpers.
- **Precondition:** every product CPU must support hardware division (`idivt`); RPi4 does.

### 6. Unwind table reduction (`-fno-exceptions` for C code)

- **Problem:** Tizen ARM `%__optflags` adds `-fexceptions` to C code too, so plain C functions also get `.ARM.exidx` / `.ARM.extab` unwind entries; across the image, exidx + extab total 22.9 MB.
- **Change:** in the GStreamer spec, append `-fno-exceptions` to the CFLAGS for C code; C++ code is unchanged.
- **Cost:** C functions lose their unwind information, so on-device `backtrace()` drops from 7 frames to 1. C++ exceptions passing through C frames, and `pthread_cancel` cleanup, are also affected. Adoption needs product confirmation.

### 7. Kernel built with LLD (remove one linker override)

- **Problem:** the kernel is already built with the LLVM toolchain, but the kdbus module Makefile hard-codes `LD = ${CROSS_COMPILE}ld`. The intermediate link of `kdbus.o` therefore still uses GNU BFD, and the kernel is not fully linked by LLD.
- **Change:** delete that line from `kernel/Makefile` in `platform/kernel/linux-tizen-modules-source`, so Kbuild provides the linker (`ld.lld` for LLVM builds, BFD for GCC builds).
- **Commit:** `1c26a478`, included in the new QB `20261125.130358`; GCC/BFD build outputs are byte-identical to before.

## Overview of Effective Optimizations

Seven schemes have measured results so far: six reduce size and one improves performance (ARM hardware division). At the whole-image level, Guarded RELR and Safe ICF reduce the image's ELF bytes by 6.78 MB and 5.57 MB respectively. For runtime memory, this week produced an on-device attribution (see "Runtime Memory"). No scheme has yet shown a measured memory reduction.

| Scheme | Category | Key data | Validation |
| --- | --- | --- | --- |
| Guarded RELR | Size | Whole-image ELF −6.78 MB (−1.07%), enabled in 1,329 ELF; dynamic relocation tables −6.92 MB | Paired whole images (E3) |
| Safe ICF | Size | Whole-image ELF −5.57 MB (−0.88%), of which `.text` −2.61 MB | Paired whole images (E3) |
| EHABI-aware ICF v2 (in-house) | Size, correctness | Keeps 98.95% of the ICF gain in Dali3 (the correctness-only fix keeps 60.5%); fixes an ARM exception-handling mis-merge bug | Package + QEMU (E4) |
| Shared runtime helpers (with in-house Clang option) | Size | GStreamer, 157 ELF: `.text` −137,584 B (−1.67%); image-wide ceiling 735 KB; no measurable performance cost on device | Package + device (E4 + E5) |
| ARM hardware division | Performance | 32-bit division takes 6.3 ns vs. 59–61 ns with the software helper, about 10% of the time | Device (E5) |
| Unwind table reduction | Size | GStreamer ELF −206,180 B (−1.49%), 13 runtime RPMs −90,648 B. Cost: stack backtraces drop from 7 frames to 1 | Package (E3 + E4) |
| Kernel built with LLD | Size, toolchain | Kernel and 59/59 modules linked by LLD; kdbus intermediate object −20.22%, final module −0.79% | Device boot (E5) |

### Whole image: RELR and Safe ICF cut ELF bytes by 6.78 MB and 5.57 MB

```mermaid
xychart-beta horizontal
    title "Whole-image ELF reduction (MB)"
    x-axis ["Guarded RELR", "Safe ICF"]
    y-axis "MB" 0 --> 8
    bar [6.78, 5.57]
```

| Scheme | Image ELF reduction | Share of baseline ELF total | Note |
| --- | ---: | ---: | --- |
| Guarded RELR | 6,783,840 B | −1.07% | RELR enabled in 1,329 ELF |
| Safe ICF | 5,569,788 B | −0.88% | Of which `.text` −2.61 MB |

Source: three RPi4 images (Baseline, RELR, ICF) built from the same sources (Baseline 1247737); all 2,838 rootfs ELF compared file by file. The baseline ELF total is 636.33 MB. The two results come from separate images and should not be added together. Figures are uncompressed ELF bytes.

### On representative components, each scheme reduces size by 0.79% to 4.2%

```mermaid
xychart-beta horizontal
    title "Size reduction on representative components (%)"
    x-axis ["Safe ICF + fix (Dali3 .text)", "Shared helpers (GStreamer .text)", "Unwind reduction (GStreamer ELF)", "Kernel with LLD (kdbus.ko)"]
    y-axis "%" 0 --> 5
    bar [4.2, 1.67, 1.49, 0.79]
```

| Scheme | Component and metric | Reduction |
| --- | --- | ---: |
| Safe ICF + fix | Dali3 `.text`, vs. ICF disabled | 4.2% |
| Shared runtime helpers | `.text` of 157 GStreamer ELF | 1.67% |
| Unwind table reduction | 157 GStreamer ELF total | 1.49% |
| Kernel built with LLD | kdbus.ko final module | 0.79% |

Source: Dali3 exact-replay relinks; GStreamer 1.24.11 single-variable GBS package A/B; Kernel LLD closing report (fixed-input A/B). Each figure is relative to its own Baseline. Components and metrics differ, so the figures cannot be added.

On performance, ARM hardware division cuts 32-bit division time to about 10% of the software helper's. See the division chart under "Key Results".

## Progress This Week

1. **The new "shared runtime helper calls" scheme passed package-level and on-device validation.**
   - `.text` across 157 GStreamer ELF shrank by 1.67% (−137,584 B). The set and order of library dependencies are unchanged.
   - On RPi4, per-division time differs by only 0.4–0.7%; pipeline run times are indistinguishable.
   - A product-form Clang driver option prototype is done.
2. **ICF: found and fixed an ARM correctness bug in upstream LLD.**
   - In Dali3, the original ICF merged 77 functions whose exception handling differs.
   - A minimal C++ program reproduced the wrong catch result under QEMU.
   - The in-house EHABI-aware ICF v2 stays correct while keeping 98.95% of the ICF gain in Dali3; the correctness-only fix keeps 60.5%.
   - The bug also reproduces on the latest LLVM main (2026-12-10). Both fixes have been ported to main, with `check-lld` at 2,648 tests and 0 failures. Upstream reproduction material is ready.
3. **ARM hardware division:**
   - On RPi4, 32-bit division takes about 10% of the software helper's time.
   - The image-wide static ceiling for 32-bit division helpers is 409,816 B.
4. **Building the kernel with LLD reached engineering closure.**
   - After removing one linker override line from the kdbus module Makefile, the RPi4 kernel, ARM decompressor and all 59 modules are linked by LLD.
   - The kdbus intermediate object shrank by 20.22% (−506,628 B), almost entirely from `.debug_str` deduplication; the final module shrank by 0.79%.
   - Three GCC/BFD build comparisons are byte-identical. The new QB kernel boots normally on the device, and 59/59 module SHAs match.
   - The higher link time and peak memory were traced to loading the shared libLLVM and to debug-string merging. None of five improvement prototypes removed the cost without side effects, so the default configuration is kept.
5. **Unwind table reduction passed package-level validation.**
   - With `-fno-exceptions` for C code, GStreamer ELF shrank by 206,180 B (−1.49%) and the 13 runtime RPMs by 90,648 B (−1.59%).
   - The cost is that on-device stack backtraces drop from 7 frames to 1; adoption needs product confirmation.
6. **Dynamic symbol table trimming entered gRPC package-level validation.**
   - The Baseline was built on the same Toolchain snapshot as the image. It is byte-identical to the image's 23 gRPC libraries (Clang/LLD 22.1.8), which makes the comparison trustworthy.
   - The whitelist has 5,808 symbols, with an estimated static saving of 929 KB. Candidate package validation is in progress.
7. **Whole-image validation:**
   - Guarded RELR cuts image ELF bytes by 6.78 MB (enabled in 1,329 ELF; relocation sections −6,918,456 B).
   - Safe ICF cuts them by 5.57 MB (`.text` −2.61 MB).
   - Both were measured on paired images built from the same sources.
8. **A whole-image census (2,837 ELF, 636 MB in total) sized the new directions:**
   - dynamic symbol tables: 64.1 MB;
   - unwind tables: 22.9 MB;
   - two TFLite libraries share 438 KB of byte-identical function bodies.
9. **On-device runtime memory analysis on the same image is complete.**
   - The 30 ELF with the most Private Dirty total 17.5 MB measured. This is mainly a fixed cost: small base libraries are relocated separately in every process.
   - About 15 MB of it sits in services started directly by systemd and cannot be shared across processes.
10. **Assessed the Chromium/WebEngine memory direction.**
    - The part a linker can influence is mainly about 5.8 MB of relocation-dirty pages per process in `libchromium-impl.so`.
    - The main levers are relative vtable layouts and the way processes are started; replacing Chromium's bundled toolchain is not needed.
    - A three-step plan is ready: identify the build flags and the sources of the dirty pages → relink with our LLD → measure multi-process runs on a device.
11. **ThinLTO, Machine Outliner and Global Function Merging are excluded as size techniques.** Each decision is backed by package-level or object-level data.

## Scheme Landscape

| Stage | Count | Schemes |
| --- | ---: | --- |
| Device validation | 3 | Shared helpers, ARM hardware division, Kernel built with LLD |
| Package/prototype validation | 4 | Guarded RELR, ICF v2 (in-house), Clang driver option (in-house), unwind table reduction |
| Component validation | 1 | Safe ICF + fix |
| Survey/mechanism | 11 | Dynamic symbol table trimming, cross-library duplicate code, writable page/RELRO sharing, Chromium relocation-dirty pages, ARM code to Thumb-2, residual section cleanup, DSO dependency trimming, runtime library replacement, WPD, Kernel DCE, Kernel CodeGen |
| Excluded/paused | 7 | ThinLTO, Machine Outliner, Function Merging, Bsymbolic/visibility, Kernel ThinLTO, Balanced Partitioning, LLD link-overhead optimization |

Eight schemes have reached component-level validation or beyond. All 11 surveyed schemes already have whole-image size data. Next, we will move the best ones into component validation based on gain and risk.

## Full Progress Table

26 schemes, ordered by stage. Evidence levels (E1–E5) are defined at the end. Key data are static bytes or measurements in a stated scenario; figures with different bases cannot be added.

| Scheme | Area | Stage | Key data | Evidence | Next step |
| --- | --- | --- | --- | --- | --- |
| Shared runtime helper calls (new) | Size | Device validation | GStreamer, 157 ELF: `.text` −137,584 B (−1.67%), ELF −121,816 B, 13 runtime RPMs −16,788 B; dependency set and order unchanged; per-division time on RPi4 within 0.4–0.7%; pipeline time indistinguishable; Private Dirty +12 KiB per process; image-wide static ceiling 735,400 B (594 ELF) | E4 + E5 | Use the Clang driver option as the product form; assess a second component |
| ARM hardware division | Size, performance | Device validation | GStreamer Core `.text` −744 B; image-wide 32-bit division helper ceiling 409,816 B; on RPi4, 32-bit division takes about 10% of the software helper's time | E2 + E5 | Confirm that all product CPUs support `idivt` |
| Kernel built with LLD (kdbus module link fix) | Size, toolchain | Device validation | Kernel, ARM decompressor and 59 modules all linked by LLD; kdbus.o −506,628 B (−20.22%), of which `.debug_str` −506,147 B; final kdbus.ko −1,292 B (−0.79%), 81 fewer redundant ARM mapping symbols; three GCC/BFD build comparisons byte-identical; new QB boots normally, 59/59 module SHAs match. Cost: kdbus.o link 5.6 → 11.9 ms, peak RSS 7,700 → 53,348 KiB | E4 + E5 (boot) | Engineering closed; Kernel owner approval and on-device kdbus functional test |
| Guarded RELR | Size | Package/prototype validation | Enabled in 1,329 ELF; relocation sections −6,918,456 B, paired ELF −6,783,840 B; LLD regression 2,557 tests, 0 failures | E3 | Re-measure memory on device with the same image |
| EHABI-aware ICF v2 (in-house) | Size, correctness | Package/prototype validation | Dali3 ICF gain retention 98.95% (fix-only version 60.5%); 3,167/3,167 folds pass audit; `check-lld` 2,560 tests, 0 failures; no false merges in 5 negative-case classes; QEMU exception test correct; original bug also reproduces on LLVM main, and the patch ported to main passes 2,648 tests with 0 failures | E4 | Component package build; on-device C++ exception path test |
| Clang driver option `-fshared-libgcc-helpers` (in-house) | Toolchain | Package/prototype validation | Off by default; relinks of 5/5 targets byte-identical to the research scheme; no new Clang driver test failures; still correct when the user passes `-lgcc` explicitly | E3 | Full toolchain regression |
| Unwind table reduction (C code `-fno-exceptions`) | Size | Package/prototype validation | Image-wide exidx + extab 22.9 MB; GStreamer package: ELF −206,180 B (−1.49%), 13 runtime RPMs −90,648 B (−1.59%). Cost: backtraces drop from 7 frames to 1 | E3 + E4 | Product owner decides whether on-device backtraces are required |
| Safe ICF + EHABI correctness fix | Size, correctness | Component validation | Relative to `--icf=none`: GStreamer ELF −17,264 B, Dali3 ELF −171,056 B (`.text` −4.2%); LLD regression 2,559 tests, 0 failures; 2,555/2,555 folds pass audit | E2 | Superseded by v2 |
| Dynamic symbol table trimming | Size | Survey/mechanism | `.dynsym` + `.dynstr` 64.1 MB, of which exports with no direct user are about 48.6 MB; 3 gRPC libraries leak about 5,900 embedded absl exports (about 1.43 MB) | E1 | gRPC version-script package A/B |
| Cross-library duplicate code | Size | Survey/mechanism | Two TFLite libraries share 438,088 B of byte-identical function bodies, plus up to 2.02 MB that differ only in addresses; two OpenBLAS variants about 8.9 MB (estimated from same-name symbols) | E1 + E2 | TFLite owner confirms the embedded version |
| Fewer writable pages per library / share relocated pages across processes | Runtime memory | Survey/mechanism | Same image, top 30 ELF by Private Dirty: 17.5 MB measured, 18.6 MB estimated from relocations; 27 small base libraries measure 13.9 MB; services started by systemd hold 15.0 MB, all private; link layout can save at most 29 virtual pages | E5 (measurement) | Feasibility assessment |
| Chromium relocation-dirty pages | Runtime memory | Survey/mechanism | Relocation writes 1,452 pages (5,808 KiB) of `libchromium-impl.so`, equal to the measured Private Dirty | E1 + E3 | Chromium owner evaluates build options |
| ARM-mode code to Thumb-2 | Size | Survey/mechanism | About 41.4 MB of exported functions are ARM mode (estimate); hand-written assembly not yet separated from compiler output | E1 | Obtain OpenBLAS build flags |
| Residual non-ALLOC section cleanup | Size | Survey/mechanism | Non-ALLOC sections 5.44 MB and section headers 3.22 MB, mostly in the tizen-debug package | E1 | Low priority |
| DSO dependency trimming | Size, startup | Survey/mechanism | GStreamer and GLib have widely spread users; `DT_NEEDED` does not reflect dynamic loading | E1 | Component owners evaluate |
| Runtime library replacement (compiler-rt / libunwind) | Size | Survey/mechanism | 2,352/2,838 ELF depend directly on `libgcc_s` | E1 | Advance shared helpers first |
| Whole Program Devirtualization | Size, performance | Survey/mechanism | Dali3 bitcode has no type metadata; whole-program-vtables not enabled in the build | E1 | Prove a closed ABI first |
| Kernel DCE | Kernel size | Survey/mechanism | Supported but not enabled in the official RPi4 kernel config; build plan ready | E1 | Same-source build comparison |
| Kernel CodeGen optimization | Kernel | Survey/mechanism | Currently `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE` | E1 | Single-variable A/B after a hotspot profile |
| ThinLTO | Size | Excluded/paused | Real effect `.text` +30,548 B (+0.37%); the apparent shrink came from a change in helper binding, which led to the shared-helper scheme | E2 | Not used as a size technique |
| Machine Outliner | Size | Excluded/paused | GStreamer ELF −2.07%, but main RPM +2.24% and 13 runtime RPMs +125,692 B | E2 | Not pursued |
| Global Function Merging | Size | Excluded/paused | Dali3 real-object allocated sections +10,760 B | E1 | Not pursued |
| `-Bsymbolic-functions` / symbol visibility | Size, runtime | Excluded/paused | Already enabled by default in GStreamer; adding it changes only the CUDA library (−5,592 B); image-wide only 150 dirty pages could be removed by such options | E3 | Paused |
| Kernel ThinLTO | Kernel | Excluded/paused | This ARM32 kernel config does not support Clang LTO | E1 | ARM32 LTO support needed first |
| Balanced Partitioning | Size | Excluded/paused | Historical LWE data: RPM −3.77%, but link time +122.5% and peak memory +15.4% | E2 | Paused |
| LLD link-overhead optimization (kernel case) | Build performance | Excluded/paused | Root causes: loading and residency of shared libLLVM (about 79% of the RSS gap), `.debug_str` merging, parallelism policy. Five prototypes (static linking, dedicated DSO, RELR, thread count, debug-string offset lookup) all trade one cost for another, e.g. static linking is 22% faster but peak memory +15% and install size +37% | E2 | Closed, default configuration kept; LLVM's own PGO/ThinLTO/BOLT is a separate direction |

## Key Results

### ICF: correctness without giving up the gain

**Problem it solves:** ICF (Identical Code Folding) shrinks code by merging functions with identical machine code. On ARM32, exception unwind information is stored outside the code, in `.ARM.exidx` / `.ARM.extab`, and upstream LLD does not compare it when merging. It therefore wrongly merges functions with the same code but different exception handling, and exceptions end up in the wrong catch handler. The correctness-only fix avoids this by never folding functions that have extab entries, but loses about 40% of the gain. v2 compares the extab contents and relocations, so functions with truly identical exception handling can still be merged. See item 3 of "What Each Optimization Changes" for the exact change.

```mermaid
xychart-beta horizontal
    title "Dali3 ICF gain retention (%, original LLD = 100%)"
    x-axis ["Fix-only", "v2 (in-house)"]
    y-axis "%" 0 --> 100
    bar [60.5, 98.95]
```

| Component | Version | `.text` saved | Original saving | Retention |
| --- | --- | ---: | ---: | ---: |
| Dali3 3.0.0 | Fix-only | 72,820 B | 120,364 B | 60.5% |
| Dali3 3.0.0 | v2 (in-house) | 119,104 B | 120,364 B | 98.95% |
| GStreamer 1.24.11 | Fix-only | 14,892 B | 15,180 B | 98.1% |
| GStreamer 1.24.11 | v2 (in-house) | 14,892 B | 15,180 B | 98.1% |

Source: 169 link outputs relinked after exact replay; `.text` byte change relative to `--icf=none` (the original includes the incorrect merges).

The fix-only version gave up about 40% of Dali3's ICF gain to stay correct. v2 rejects only merges whose exception handling truly differs, so it recovers almost all of the gain, and all 3,167 merges pass the audit.

### Division: the performance gain of the hardware instruction

```mermaid
xychart-beta
    title "RPi4 32-bit unsigned division time (ns)"
    x-axis ["Static helper (current)", "Shared helper", "Hardware division"]
    y-axis "ns" 0 --> 70
    bar [59.35, 59.70, 6.32]
```

| Operation | Static helper (current) | Shared helper | Hardware division |
| --- | ---: | ---: | ---: |
| 32-bit unsigned division | 59.35 ns | 59.70 ns | 6.32 ns |
| 32-bit signed division | 61.41 ns | 61.66 ns | 6.31 ns |
| 64-bit unsigned division | 302.80 ns | 304.76 ns | 305.71 ns |

Source: RPi4 on-device microbenchmark, Tizen Clang/LLD 22.1.8, median of 10 interleaved runs per group.

64-bit division has no hardware instruction, so all three variants call a helper. The overhead of the shared helper call is negligible. The question for hardware division is whether every product CPU supports `idivt`.

### GStreamer package comparison

| Method | Change in compressed bytes of 13 runtime RPMs | Note |
| --- | ---: | --- |
| Shared runtime helper calls | −16,788 B | No visible performance cost; validated on device |
| C code `-fno-exceptions` | −90,648 B | Cost: backtraces drop from 7 frames to 1 |
| Machine Outliner | +125,692 B | ELF shrinks, but compressed RPMs grow |

Source: GStreamer 1.24.11 single-variable GBS package A/B. Each method was built with the same GStreamer sources and dependencies, changing only one variable. `-fno-exceptions` saves the most, but at the cost of on-device backtraces, which needs a product decision.

### Kernel built with LLD: size gain and link cost

```mermaid
xychart-beta
    title "kdbus bytes: BFD vs. LLD (KB)"
    x-axis ["kdbus.o", ".debug_str", "kdbus.ko"]
    y-axis "KB" 0 --> 2600
    bar [2505.2, 602.0, 162.6]
    bar [1998.6, 95.8, 161.3]
```

| Metric | BFD | LLD | Change |
| --- | ---: | ---: | ---: |
| kdbus.o intermediate object | 2,505,192 B | 1,998,564 B | −20.22% |
| of which `.debug_str` | 601,961 B | 95,814 B | −84.08% |
| kdbus.ko final module (stripped) | 162,584 B | 161,292 B | −0.79% |
| Median link time | 5.647 ms | 11.878 ms | +110.33% |
| Peak RSS of the link process | 7,700 KiB | 53,348 KiB | +592.83% |

Source: Kernel LLD closing report (LLD-Image-Verify kernel-result, commit 9ba50d3), RPi4 ARMv7l kernel 6.12.80, fixed-input A/B. In the chart, the first bar group is BFD and the second is LLD.

- **Gain:** LLD merges debug strings that BFD does not deduplicate, so the intermediate object shrinks markedly.
- **Final module:** debug information is stripped, which leaves a gain of only 0.79% (−1,292 B). Most of it comes from 81 fewer redundant ARM data mapping symbols in the symbol table; `.text`, `.rodata`, `.data` and `.bss` are unchanged.
- **Cost:** this kind of small link is slower and uses more memory.
- **Root cause:** loading and residency of the shared libLLVM (about 79% of the RSS gap) and debug-string merging. None of five improvement prototypes improved time, memory and install size together, so the default configuration is kept.

## Whole-Image Census

```mermaid
xychart-beta horizontal
    title "Main parts of Baseline rootfs ELF (MB)"
    x-axis [".text", ".dynsym + .dynstr", ".ARM.exidx + .ARM.extab", "Non-ALLOC sections", "Section headers"]
    y-axis "MB" 0 --> 400
    bar [370.5, 64.1, 22.9, 5.4, 3.2]
```

| Part | Size | Share of all ELF | Related direction |
| --- | ---: | ---: | --- |
| `.text` code | 370.5 MB | 58.2% | Shared helpers, ICF, hardware division, cross-library duplicates |
| `.dynsym` + `.dynstr` dynamic symbol tables | 64.1 MB | 10.1% | Symbol table trimming: 48.6 MB with no direct user |
| `.ARM.exidx` + `.ARM.extab` | 22.9 MB | 3.6% | Unwind table reduction (trade-off with backtraces) |
| Non-ALLOC sections | 5.4 MB | 0.9% | Mostly in the tizen-debug package |
| Section headers | 3.2 MB | 0.5% | Low priority |

Source: section census of all ELF in the RPi4 Baseline rootfs (2,837/2,837 files SHA-verified, 636.3 MB in total).

The census maps the new directions to specific sections and libraries. Symbol tables and unwind tables together are about 87 MB, the main size source besides `.text`. Two TFLite libraries also share 438 KB of byte-identical function bodies, and about 41.4 MB of exported functions are ARM mode (estimate).

## Runtime Memory

This week the work extended from static size to runtime memory, focusing on per-process Private Dirty that cannot be shared.

```mermaid
pie showData
    title RPi4 idle PSS breakdown (KiB, 51 resident processes)
    "Anonymous memory (heap, stack, JIT)" : 119276
    "ELF mappings: other PSS" : 86934
    "ELF mappings: Private Dirty" : 44276
    "Other files, devices, GPU" : 18643
    "Rounding and sampling residual" : 1355
```

Source: RPi4 idle smaps snapshot (51 stable processes; median of 3 rounds). Total PSS is 270,484 KiB, of which ELF-mapping Private Dirty is 16.4%.

**Relocation estimates match measured Private Dirty library by library.** The table shows the top 10 ELF by Private Dirty; for the top 30, 17,508 KiB is measured against 18,640 KiB estimated.

| Library | Measured Private Dirty | Relocation estimate | Relocated pages × processes |
| --- | ---: | ---: | ---: |
| libcrypto.so.3 | 2,088 KiB | 2,784 KiB | 58 × 12 |
| libstdc++.so.6.0.33 | 1,124 KiB | 1,032 KiB | 6 × 43 |
| libgallium-24.3.4.so | 1,088 KiB | 1,072 KiB | 67 × 4 |
| libxml2.so.16.1.1 | 932 KiB | 888 KiB | 6 × 37 |
| libgio-2.0.so.0.8000.5 | 848 KiB | 936 KiB | 6 × 39 |
| libblkid.so.1.1.0 | 784 KiB | 860 KiB | 5 × 43 |
| libcynara-commons.so.0.27.0 | 596 KiB | 656 KiB | 4 × 41 |
| libsystemd.so.0.27.1 | 592 KiB | 640 KiB | 4 × 40 |
| libc.so.6 | 580 KiB | 612 KiB | 3 × 51 |
| ld-linux.so.3 | 580 KiB | 612 KiB | 3 × 51 |

Source: three idle snapshots of the same RPi4 image; 30/30 ELF copied read-only from the device and SHA-verified before analysis. Estimate = pages that relocation must write at load × number of processes loading the library × 4 KiB.

- **Finding:** Private Dirty in ELF comes mainly from each process relocating the libraries on its own. Of the top 30 libraries, 27 are small base libraries. Relocation writes only 2–6 pages in each, but 20–50 processes load each one separately.
- **What it means:**
  - A page becomes dirty as long as it holds even one relocation, so cutting the relocation count alone frees few pages.
  - By process origin: services started directly by systemd hold about 15.0 MB, all private. Applications forked after launchpad pre-start hold only 3.0 MB, and another 1.7 MB is already shared.
  - Changing the link layout can save at most 29 virtual pages.
  - So the main lever is to fork resident services from a pre-initialized process too, so that relocated pages are shared. This concerns how the system starts processes and needs evaluation by the system owner.
- **Chromium:** on the image that runs Chromium, relocation writes 1,452 pages (5,808 KiB) of `libchromium-impl.so`, exactly the measured Private Dirty. Chromium uses its own bundled LLD, so this must be handled in Chromium's build.
- **Runtime cost of shared helpers:** the code segment shrinks, but each process writes a few more GOT entries. A single GStreamer process measured Private Dirty +12 KiB.

## In-house LLVM/LLD Changes and Tools

This week produced four in-house toolchain changes. All are kept in the research repository; none is submitted for formal review during the research phase.

| Change | Purpose | Validation |
| --- | --- | --- |
| LLD ARM EHABI ICF correctness fix | No longer merges ARM functions whose exception handling differs | LLD regression 2,559 tests, 0 failures; 2,555/2,555 folds in real components pass audit |
| LLD EHABI-aware ICF v2 | Functions with identical unwind information can still be merged, recovering the size lost to the fix | `check-lld` 2,560 tests, 0 failures; 3,167 folds pass audit; 5 negative-case classes; QEMU exception test |
| Clang driver option `-fshared-libgcc-helpers` | In dynamic links, runtime helpers bind to the shared `libgcc_s` first instead of being copied into every library | Relinks of 5/5 targets byte-identical; no new driver test failures |
| Guarded RELR | Enables RELR compression of relative relocations where compatibility is assured | LLD regression 2,557 tests, 0 failures; paired image comparison |

Supporting validation tools:
- exact-replay relinking (reproduce the original output's SHA first, then change one variable);
- EHABI input-level fold audit;
- whole-image ELF census;
- relocation-dirty-page analysis.

## Plan for Next Week

1. **Shared helpers:** finish the Clang driver option and run a full toolchain regression; assess rollout on a second component.
2. **EHABI-aware ICF v2:** component package build, and on-device testing of C++ exception paths.
3. **Runtime memory:** with the system owner, assess the feasibility and gain of forking resident services from a pre-initialized process (about 15 MB of private dirty pages falls in this class). The link-layout direction has a small gain and is not pursued for now.
4. **Dynamic symbol tables:** version-script package A/B on gRPC.
5. **Kernel DCE:** same-source build, compare vmlinux size.
6. **Upstream report of the ICF bug:** reproduction material and mainline patches are ready. Whether to submit will be decided after the research phase.
7. **Kernel built with LLD:** engineering is closed and goes to the Kernel owner for approval. The on-device kdbus functional test will follow the owner's schedule.

## Risks and Support Needed

- **Validation platform:** the TV image has not yet been adapted to LLD. All current results are based on Tizen headed RPi4 and need re-checking on TV.
- **Decisions or confirmations needed from owners:**
  - Does the product need on-device backtraces? (This decides whether unwind table reduction can proceed.)
  - Do all product CPUs support hardware division (`idivt`)?
  - Do the two TFLite libraries embed the same TFLite version?
  - Can Chromium's build adopt options that reduce relocations? (Chromium uses its own bundled LLD and is not affected by Tizen LLD changes.)
  - Can resident services be forked from a pre-initialized process so that relocated pages are shared? (System owner; about 15 MB of private dirty pages.)
  - Can the switch of the kdbus intermediate link to LLD be merged, and is the time and memory cost of this kind of small link acceptable? (Kernel owner.)
- **Resources:** Kernel DCE must be built on the large intranet machine; device validation needs a fixed RPi4 time window.

## Evidence Levels

| Level | Meaning |
| --- | --- |
| E1 | Mechanism, source code, or whole-image static census |
| E2 | Controlled component A/B: exactly reproduce the original output, then relink changing only one variable |
| E3 | Package build, or static comparison of paired images |
| E4 | Package build plus isolated QEMU functional validation, or a local prototype plus full regression tests |
| E5 | Paired measurement on a real RPi4 |

No scheme has reached TV product acceptance yet.
