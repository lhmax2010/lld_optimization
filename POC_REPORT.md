# Tizen ARM32 Dual Orderfile Workflow PoC

## Motivation

Low-memory TV platforms need responsive startup and a small resident executable-code working set. Function-section ordering can concentrate startup code in fewer pages. This PoC measures the effect on latency and executable mappings separately so a reduction in static pages cannot mask a runtime regression.

Chromium's native Orderfile workflow uses Chromium build configuration, Android device training, and product-specific collection and symbolization. The upstream tools document both 32-bit ARM and ARM64. A general Tizen GBS RPM needs its own source and spec integration, ARM/Thumb identity checks, and a reproducible GBS link. The LLVM-native route uses LLVM's Temporal instrumentation, compiler-rt and Offline Balanced Partitioning to generate an Orderfile from the Tizen toolchain's own profile data. The Google-compatible route remains a tested control and an optional optimization path. [Chromium Orderfile documentation](https://chromium.googlesource.com/chromium/src/%2B/b75daeaaebc81692e63a059a644c8e07ad1508e4/docs/orderfile.md) · [WebEngine integration plan](WEBENGINE_INTEGRATION_PLAN.md)

## Approach

![Dual workflow architecture](WORKFLOW_ARCHITECTURE.svg)

Each H.264 workflow independently trains FFmpeg 8.0.1, ranks verified training identities, projects the result onto the same Release inputs, and produces an optimized GBS codec RPM. The Entry route resolves ARM/Thumb return sites to verified functions. The Temporal route retains independent traces and verifies Build IDs before merging. Both preserve exact Release identity and actual placement, with ICF and CDSort disabled for the device comparisons. The validator checks Thumb state, dynamic ABI, map-relative EHABI coverage and byte-identical I420 images.

### Applicability

End-to-end validation covers the two-TU ARM32 Demo and the included FFmpeg GBS configuration. A new RPM needs buildable source, a spec with separate instrumented Training and uninstrumented Release builds, compatible function sections and LLD configuration, and a way to seal or capture Release link inputs. It also needs a representative training workload, profile-to-Release mapping with Build ID, TU and object/ELF/Map evidence, and package-specific ABI, unwind and functional checks. An already-built RPM with no matching relink inputs cannot be optimized by applying an Orderfile to it.

## Results

### H.264 complete dual-workflow experiment

A Raspberry Pi 4 ran a shared uninstrumented Release with three codec layouts. There were 108 valid formal observations across cold, warm and steady conditions, with 12 complete paired blocks per condition. The 27 pilot observations were excluded. Cold and warm refer to verified residency of the codec and input files. The shared GBS-built observer separately measured first successful decoded frame and process exit from a pre-fork timestamp.

Cells show arm medians and, where given, paired median percentage changes against Baseline with 95% bootstrap CIs. A paired percentage comes from within-block changes, so its direction can differ from the difference between arm medians.

| Metric | Baseline | Google-compatible | LLVM-native N0 |
| --- | ---: | ---: | ---: |
| Cold one-frame task, ms | 79.18 | 67.29 / −15.35% [−17.36, −12.95] | 71.86 / −9.64% [−11.12, −8.10] |
| Cold first decoded frame, ms | 72.97 | 60.85 / −15.73% [−17.77, −14.58] | 66.12 / −9.46% [−11.00, −7.76] |
| Warm one-frame task, ms | 44.25 | 44.61 / −0.43% [−1.18, +1.71] | 45.37 / +1.53% [−0.12, +10.75] |
| Warm first decoded frame, ms | 38.17 | 38.56 / +0.17% [−1.25, +2.35] | 39.29 / +2.55% [+0.48, +8.73] |
| Steady 192-frame decode, ms | 2,013.35 | 2,016.22 / +0.01% [−1.59, +3.70] | 2,018.70 / +0.61% [−0.52, +1.99] |
| Steady 720p decode, fps | 95.36 | 95.23 / −0.01% [−3.50, +1.62] | 95.11 / −0.61% [−1.94, +0.53] |
| Cold user + system CPU, ms | 58.99 | 55.46 / −5.05% [−8.29, −1.59] | 57.54 / −2.84% [−5.43, +0.26] |
| Cold major / minor process faults | 6 / 1,986 | 3 / 1,967 | 5 / 1,969 |
| Codec executable RSS / PSS, KiB | 316 / 316 | 224 / 224 (−29.11%) | 240 / 240 (−24.05%) |
| Static 4 KiB pages / 64 KiB windows, same 253-function DEV set | 74 / 12 | 54 / 5 | 54 / 5 |
| Placed / observed identities | — | 320 / 320 | 313 / 325 |
| Known training code-byte coverage | — | 100% | 99.66% |
| Codec .text / ELF, bytes | 899,564 / 6,718,880 | 899,636 / 6,719,152 | 899,604 / 6,719,152 |
| Comparable rebuilt codec-only RPM, bytes | 1,542,344–1,542,840 across the two replay lanes | 1,547,616 | 1,547,156 |
| ARM Thunks, count / bytes | 15 / 180 | 15 / 180 | 15 / 180 |
| Physical functional check | 252 reference frames | 252 matching frames | 252 matching frames |

The original deployed Baseline was a full FFmpeg RPM (3,651,672 bytes). The candidates are codec-only RPMs. The codec-only Baseline sizes in the table come from the G and N replay lanes. All sortable functions were placed. The 12 other Temporal identities had separately verified Release inline-only evidence. Both candidates matched 90 I420 frames per variant in the QEMU oracle.

The direct comparison puts N0 **6.79% slower** than Google-compatible for the cold task (95% CI **+4.95% to +9.94%**) and **8.23% slower** to the first decoded frame (95% CI **+7.06% to +10.92%**). Warm task and steady throughput improvements remained inconclusive. The exploratory warm first-frame metric increased for N0. Executable RSS/PSS is descriptive (three untimed measurements per arm). Hardware PMU was unavailable, so these results do not establish an I-cache or iTLB mechanism. [All H.264 paired aggregates](evidence/summary/PERFORMANCE_COMPARISON.tsv) · [Cold benchmark figure](BENCHMARK_COMPARISON.svg)

### H.264 workflow cost

| Cost or output | Baseline | Google-compatible | LLVM-native N0 |
| --- | ---: | ---: | ---: |
| Instrumented Training GBS wrapper elapsed, s | — | 135.72 | 138.99 |
| Training wrapper peak RSS, KiB | — | 395,260 | 500,976 |
| Approximate compile/link interval, s | — | 13 | 16 |
| Instrumented codec ELF, bytes | — | 6,805,684 | 9,454,736 |
| QEMU training wall time, median of four runs, ms | 90 | 95 | 115 |
| QEMU training peak RSS, median, KiB | 24,726 | 24,708 | 25,724 |
| Four raw captures, bytes | — | 24,380 | 1,132,192 |
| Entry symbolization / all raw processing, s | — | 0.410 / 0.411 | Not applicable / 0.066 |
| Prepared-input generator pair, median, ms | — | 97.8 | 24.5 |
| Individual generator peak RSS, median of four repeats, KiB | — | 22,394 | 7,240 |
| Processing, generation and publication, s / peak KiB | — | 2.79 / 74,920 | 9.55 / 335,532 |
| GBS Release replay wrapper, s | — | 249.65 | 187.66 |
| Sum of observed segments, s | — | 388.53 | 336.66 |

The GBS Training wrappers overlapped and include dependency and build-root setup and RPM packaging. Time from wrapper start to %prep was about 80 s and 79 s, respectively, and includes other work. No separate one-time initialization timer was recorded. The generator median covers pairs of independent invocations across four interleaved repeats. The native publication measurement includes full and prefix profiles and a native candidate batch. The segment sum excludes gaps, separate setup and oracle time. An equal-scope full workflow elapsed time was unavailable. [Original cost aggregates](evidence/summary/WORKFLOW_COST_COMPARISON.tsv) · [Cost-scope supplements](evidence/summary/H264_COST_SCOPE_SUPPLEMENT.tsv)

### MPEG-2 dual-generator experiment

This earlier experiment held the LLVM Temporal collector fixed. The two candidates use Google Clustering and LLVM BP on the same semantic inputs. The first timed frame overlaps a training prefix. The 90 valid formal observations cover 12 cold blocks, 12 warm blocks and 6 steady blocks. A separate 36-observation 720p confirmation used an input absent from training. Three baseline-only pilots per condition and nine invalid earlier pilot attempts are excluded from the formal results.

| Metric | Baseline | Temporal + Google Clustering | Temporal + LLVM BP |
| --- | ---: | ---: | ---: |
| Cold one-frame task, ms | 32.18 | 32.97 / +3.73% [+0.77, +6.26] | 33.20 / +3.47% [+1.00, +9.76] |
| Separate 720p cold task, ms | 85.30 | 87.86 / +2.18% [−0.73, +4.90] | 87.39 / +1.73% [+1.32, +3.97] |
| Warm one-frame task, ms | 19.73 | 19.92 / +1.40% [−3.35, +3.89] | 19.70 / +1.03% [−6.73, +4.26] |
| Steady 240-frame decode, ms | 1,629.99 | 1,624.88 / −0.03% [−4.72, +3.30] | 1,620.45 / −0.38% [−3.81, +5.01] |
| Steady 720p decode, fps | 147.24 | 147.70 / +0.03% [−3.15, +5.05] | 148.11 / +0.38% [−4.57, +4.04] |
| Cold major / minor process faults | 3 / 745 | 2 / 733 | 2 / 734 |
| Codec executable RSS / PSS, KiB | 148 / 148 | 96 / 96 (−35.14%) | 100 / 100 (−32.43%) |
| Ranked 4 KiB pages / 64 KiB windows | 36 / 6 | 19 / 2 | 19 / 2 |
| Codec .text / ELF, bytes | 290,964 / 2,654,568 | 291,044 / 2,654,760 | 291,028 / 2,654,776 |
| Full FFmpeg RPM, bytes | 2,841,256 | 2,843,084 | 2,842,460 |
| ARM Thunks, count / bytes | 15 / 180 | 15 / 180 | 15 / 180 |

Both candidates reduced ranked 4 KiB pages by **47.22%**, matched 198 of 205 observed identities, and matched the Baseline pixels in the 72-frame and 240-frame oracles. The cold task nevertheless took longer in the original experiment. The 720p confirmation also found a smaller BP slowdown. Its Google estimate, the original warm results, and the steady results were inconclusive. The harness timed process exit and had no verified first-frame timestamp. Executable RSS/PSS uses three untimed snapshots per arm. Hardware PMU and a separate matched two-workflow cost comparison were unavailable for MPEG-2. [MPEG-2 paired aggregates](evidence/summary/MPEG2_PERFORMANCE_COMPARISON.tsv) · [MPEG-2 layout aggregates](evidence/summary/MPEG2_RELEASE_LAYOUT.tsv)

### Attribution and independent checks

The separate H.264 five-arm holdout recorded 150 formal observations. With the generator held fixed, Temporal was slower than Entry by **+8.34%** with Google Clustering (95% CI **+4.26% to +20.98%**) and **+16.20%** with LLVM BP (95% CI **+9.78% to +23.78%**). The fixed-collector contrasts remained inconclusive. This points to the collector and its associated training inputs as a more promising investigation area than a standalone generator swap. No N4 candidate was built. The approved summaries are available. The underlying five-arm observations stay in controlled storage.

The earlier clean-root acceptance reran both workflows and included a separate 54-observation board smoke test for execution and cleanup. The smoke observations are independent of the formal performance estimates above. The HQ documentation freeze was checked offline. Intranet acceptance is pending manual execution. [Local validation](LOCAL_VALIDATION.md) · [Evidence scope](PERFORMANCE_EVIDENCE_SCOPE.md) · [Workflow comparison](GOOGLE_VS_OUR_WORKFLOW.md)

## Next Steps

1. Define a common Orderfile Workflow framework with a generic GBS Package Adapter, a Package Manifest and one CLI for training, generation, relinking and validation.
2. Improve Temporal capture quality and function identity coverage. Measure which gaps affect startup and use separately held-out workloads to evaluate startup-aware and page-aware layouts.
3. Add multi-thread and multi-DSO support. Validate ARM32 Thunk placement and EHABI coverage under the relevant LTO and ICF configurations.
4. Adapt the workflow to EFL and evaluate ARM32 WebEngine on product workloads against the existing product flow, Google-compatible and LLVM-native. The EFL feasibility inventory covers 76 shared objects and modules. Matching source, reproducible GBS dependencies and build permissions remain open. [EFL feasibility](EFL_ADAPTATION.md) · [WebEngine integration plan](WEBENGINE_INTEGRATION_PLAN.md)
