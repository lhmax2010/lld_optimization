# Google-compatible and LLVM-native Orderfile Workflows

## Workflow architectures

| Stage | Google-compatible, G-G | LLVM-native, T-BP |
| --- | --- | --- |
| GBS Training | Bare Clang entry instrumentation with a real, bounded ARM/Thumb entry recorder | LLVM IR instrumentation with Temporal profiling and compiler-rt |
| Capture | Four isolated process executions across two training scenarios. Record load-relative return PCs and the decode phase. | Four independent processes exposing native profraw with the DSO Build ID and verified first-frame marker. |
| Processing | Check PT_LOAD, load bias, exact BL/BLX return site, ARM/Thumb state, ELF function range, ET_REL ownership and TU. | Map actual profile names and IRPGO TU identity. Merge complete and startup traces and verify the retained independent sequences. |
| Generate | Pinned Chromium clustering objective and deterministic tie-break. | Unmodified LLVM BP via llvm-profdata order. |
| Project and link | Complete source sequences first, then exact Release projection, GBS Orderfile replay, actual placements, ARM ABI/EHABI, Thunk and I420. | Same Release closure and same gates, with separately proven inline-only identities. |

The original N1/N2/N3 research artifacts were validated for the scope recorded in the selection receipt. No enhancement met the native DEV promotion criteria, so the full LLVM BP design remains N0. The recorder and generator interface is Chromium-style. It does not establish exact behavioral equivalence with the currently deployed native HQ WebEngine collector, process handling or product generator.

## Original independent H.264 device comparison

The three variants share the exact uninstrumented Release closure and runtime dependencies. The Raspberry Pi 4 used the same GBS-built measurement observer in all three arms. Its first successful decode follows the pre-fork timestamp and precedes process exit. Cold and warm describe codec-file and input-file residency verified with mincore. Twelve complete paired blocks per condition produced 108 valid formal and 27 valid pilot samples. Pilot samples were excluded from the estimates. The safe comparison units are per-block median effects with 20,000 paired bootstrap resamples.

| Metric | Baseline | G-G | T-BP |
| --- | ---: | ---: | ---: |
| Cold task median, process to exit | 79.18 ms | 67.29 ms | 71.86 ms |
| Cold task paired change vs baseline | — | −15.35% [−17.36%, −12.95%] | −9.64% [−11.12%, −8.10%] |
| Cold first decoded frame median | 72.97 ms | 60.85 ms | 66.12 ms |
| Cold first frame paired change vs baseline | — | −15.73% [−17.77%, −14.58%] | −9.46% [−11.00%, −7.76%] |
| Warm task median / paired change vs baseline | 44.25 ms | 44.61 ms / −0.43% | 45.37 ms / +1.53% |
| Steady 192-frame decode median | 2,013.35 ms / 95.36 fps | 2,016.22 ms / 95.23 fps | 2,018.70 ms / 95.11 fps |
| Cold user+system CPU median | 58.99 ms | 55.46 ms | 57.54 ms |
| Cold major/minor faults, medians | 6 / 1,986 | 3 / 1,967 | 5 / 1,969 |
| Codec executable RSS/PSS median | 316 KiB | 224 KiB (−29.11%) | 240 KiB (−24.05%) |
| Static 4 KiB / 64 KiB pages, shared 253-function DEV outline set | 74 / 12 | 54 / 5 | 54 / 5 |
| Observed / verified Release ranks / verified Release inline-only | — | 320 / 320 / 0 | 325 / 313 / 12 |
| Known Training code-byte coverage | — | 100% | 99.66% |
| .text / ELF bytes | 899,564 / 6,718,880 | 899,636 / 6,719,152 | 899,604 / 6,719,152 |
| Thunk count / bytes | 15 / 180 | 15 / 180 | 15 / 180 |
| Functional equivalence | 252 board frames | 252 matching board frames and 90 QEMU frames | 252 matching board frames and 90 QEMU frames |

N0 was **+6.79%** slower than G-G for the cold task (**95% CI +4.95% to +9.94%**), and exceeded the +3% practical non-inferiority margin. Warm task and steady throughput benefits relative to baseline were inconclusive. Executable RSS/PSS above is descriptive, three untimed snapshots per arm. Unwind scope is map-relative EHABI and extab reference equivalence. Hardware PMU was unavailable. Static code-page coverage and process faults do not identify an instruction-cache mechanism. [Evidence scope](PERFORMANCE_EVIDENCE_SCOPE.md)

## Training and generation cost

| Scope | G-G | T-BP |
| --- | ---: | ---: |
| Instrumented GBS Training wrapper elapsed | 135.72 s | 138.99 s |
| Training wrapper peak RSS | 395,260 KiB | 500,976 KiB |
| Approximate make compile/link interval | 13 s | 16 s |
| Instrumented codec ELF | 6,805,684 B | 9,454,736 B |
| Matched QEMU training wall median, four runs | 95 ms | 115 ms |
| Four original raw captures | 24,380 B | 1,132,192 B |
| Raw to verified trace | 0.411 s | 0.066 s |
| Two independent prepared-input generator runs, median | 97.8 ms | 24.5 ms |
| Generator process peak RSS median, four repeats | 22,394 KiB | 7,240 KiB |
| Processing + generation + publication | 2.79 s | 9.55 s including the native candidate batch |

The observed compiler stage is coarse old GBS worker timestamps. Wrapper totals include dependency and build-root initialization, overlapping host work and RPM packaging. The one-time initialization cost was unavailable as a separate timer. QEMU time measures host execution of the target binaries. LLVM avoids address symbolization and was faster with prepared generator inputs, while G-G used smaller raw captures and an instrumented ELF with lower wrapper peak RSS in these measurements. Whole-workflow timing did not use an equal repeated measurement scope.

## Crossover and attribution on a fresh holdout

A second H.264 dataset was evaluated with A, G-G, T-BP, T-G and G-BP. T-G used the unchanged native Temporal traces and Google Clustering. G-BP used Entry's exact sequences and a temporary verified LLVM sorting-only carrier. It was never a PGO input. Both new models used the same sealed Release and passed exact placement and function oracles.

| Fixed factor | New cold process-to-exit change, 95% CI |
| --- | ---: |
| Google generator, Temporal vs Entry | +8.34% [+4.26%, +20.98%] |
| LLVM BP generator, Temporal vs Entry | +16.20% [+9.78%, +23.78%] |
| Temporal collector, Google vs LLVM BP | +1.44% [−4.96%, +8.24%] |
| Entry collector, LLVM BP vs Google | −2.12% [−16.52%, +4.28%] |

The internal experiment recorded 150 rows and 252 matched device oracle frames per variant. Cold first-frame results followed the two fixed-generator contrasts. The results identify the collector-input bundle more clearly than a standalone generator advantage. The 312 common Release identities, eight Entry-only identities and one Temporal-only identity are independently enumerated. No individual identity or page is proven responsible for timing. Keep G-G as the current cold-start reference for these inputs. The Entry + BP result remains experimental, and no N4 candidate was built. [Evidence scope](PERFORMANCE_EVIDENCE_SCOPE.md)

## Separate MPEG-2 evidence

The earlier MPEG-2 GBS experiment held its Temporal collector constant and varied the two generators. The static ranked page count fell 47.22% while cold process-to-exit increased 3.47% (BP) and 3.73% (Google). Exact first-frame latency was unavailable. Warm and steady results were inconclusive and the executable-code RSS/PSS decrease of about 32%–35% was descriptive with three samples per arm. Use this distinct experiment to evaluate workflow completeness and workload dependence, without pooling its performance with H.264.

[WebEngine product experiment plan](WEBENGINE_INTEGRATION_PLAN.md)
