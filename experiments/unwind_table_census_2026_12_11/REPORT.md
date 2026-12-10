# O3 — ARM EHABI unwind section census

**Status: PARTIAL; evidence: E1.** The static section census is complete. A true “pure C” set and safe unwind removal cannot be proved from dynamic imports alone.

## Input identity and classification

The isolated Baseline 1247737 rootfs was matched against the saved inventory: **2,837/2,837 ELF SHA-256** values agree. A similarly named older inventory matched only 2,224/2,837 and was rejected before analysis. Hardlink aliases follow the saved primary-ELF inventory convention. The total is **11,896,248 B `.ARM.exidx` + 10,960,474 B `.ARM.extab` = 22,856,722 B**. These are on-disk section bytes, not runtime PSS.

| Screen | ELF | `.ARM.exidx` | `.ARM.extab` | Combined |
|---|---:|---:|---:|---:|
| Literal `__gxx_personality_v0`, any `__cxa_*`, `_Unwind_RaiseException`, libstdc++, or dynamic extab personality marker | 2,821 | 11,788,624 | 10,917,544 | 22,706,168 B |
| No literal marker | 16 | 132,520 | 47,800 | 180,320 B |
| Strong exception screen, excluding generic `__cxa_finalize`/`__cxa_atexit` alone | 957 | 9,377,352 | 10,422,112 | 19,799,464 B |
| No strong marker | 1,880 | 2,543,792 | 543,232 | 3,087,024 B |

`__cxa_finalize` occurs in ordinary C programs; treating it alone as proof of C++ exception use collapses the apparent no-marker set to 16 ELF. The looser **3,087,024 B** pool is an *upper-bound screening pool*, not an identified pure-C set or realizable saving. It includes 29,766 B in separate debug copies; excluding those copies leaves **3,057,258 B**. The strict no-marker pool excluding debug copies is **150,554 B**. Static personalities and local symbols may not appear in `.dynsym`; zero dynamic extab personality relocation hits does not prove absence of EHABI use. Link-time source language and runtime consumers remain UNKNOWN.

Among the no-strong-marker examples, `libgstreamer-1.0.so.0.2411.0` has **19,440 B** of unwind sections and an already restored package environment. It is a practical narrow A/B candidate only after its source language, plugin callbacks, backtrace and cancellation contracts are checked. Larger candidates such as systemd, crypto and OpenBLAS carry broader runtime and support risk. No candidate was rebuilt in O3.

## Flag origin and runtime contracts

The saved Unified build configuration defines ARMv7l `%__optflags` with **`-fexceptions`**; the ARMv7l line does **not** explicitly add `-fasynchronous-unwind-tables`, whereas the saved x86 lines do. The saved libphonenumber build log also shows actual ARM Clang C/C++ argv with `-fexceptions`. These inputs establish a requested flag; they do not prove which specific Clang default or source directive produced every exidx/extab entry. `-funwind-tables` and `-fasynchronous-unwind-tables` were not observed in that sampled ARM command. See the existing `build_env_recovery` configuration evidence and GBS build log; the output is not copied here because it contains local build paths.

| User of unwind information | Effect if required entries disappear |
|---|---|
| C++ throw/catch, including exceptions across C callbacks | May fail to find handlers or terminate; mandatory functional gate. |
| `pthread_cancel` forced unwind and cleanup | Cleanup or cross-frame unwinding may fail; mandatory gate. |
| Crash reporting, stack traces, `backtrace` and debugger unwind | Frames can be missing or wrong; diagnostic regression even without C++ source. |
| Signal/async unwinding and profilers | Coverage and call chains may degrade; ABI and sampling mode dependent. |

The next experiment should use one verified C-only GStreamer library or similarly bounded package, with identical source/dependencies, exact R0 replay, and only the unwind flag changed for that target. Compare exidx/extab, ELF/RPM, ABI, backtrace, cancellation and plugin/error paths. No global flag change follows from this census.

## Evidence and limits

[Per-ELF classification](elf-unwind-classification.csv), [aggregate JSON](summary.json), and [read-only script](census.py) are reproducible from the saved rootfs and matching inventory. Classification CSV SHA-256: `6427a8c234e885ed871dc64d6fe7c668f19a83e801b8f3bbe8f2fb4b904e604d`. The original rootfs, source inventories and raw build logs remain local. Runtime behavior, realized image compression, memory and performance are NOT_TESTED.
