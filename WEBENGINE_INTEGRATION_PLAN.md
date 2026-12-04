# WebEngine Integration Plan

This plan reuses the sealed FFmpeg workflow and validator. A Tizen FFmpeg result is evidence for the integration mechanism on ARM32. It does not predict WebEngine launch performance. No WebEngine build, change to the in-use HQ package or replacement of the product orderfile was made.

## Public background and product inputs

- Establish the effective product settings from the shipping spec, expanded GN flags and actual linker response. Capture the evidence configuration and the product Orderfile configuration separately.
- Confirm the product trace format, process boundaries, first observation order and drop handling. Chromium upstream documents a bare hook and a build, run, cluster and target-Orderfile pipeline. [Chromium orderfile documentation](https://chromium.googlesource.com/chromium/src/%2B/b75daeaaebc81692e63a059a644c8e07ad1508e4/docs/orderfile.md) · [Chromium recorder](https://chromium.googlesource.com/chromium/src/%2B/128.0.6613.84/base/android/orderfile/orderfile_instrumentation.cc)

## Product entry gate

1. Identify every startup-relevant DSO and executable by Build ID, source/configuration digest and selected GN target. Supply expanded GBS macros, Ninja response files, linker scripts, unstripped ELF, Map and LLD reproduce archives. Capture the version, revision and payload SHA of the actual bundled linker and platform linker independently. Keep the shipped linker fixed inside a layout-only comparison.
2. Confirm Compile and link settings for ThinLTO, PGO, function sections, ICF, GC, section split and linker script placement. Preserve actual post-LTO backend ET_REL, promotion/name mapping, live section and ICF/GC diagnostics. Require exact Training-to-Release provenance, not a guessed internal alias. Validate the actual input-section partition and order within it.
3. Agree on process roles and synchronized phase boundaries with the product team. Validate per-process and per-DSO offset origin, load bias, Build ID, Thumb state, dropped counters and profile lifecycle. Include renderer or utility process activity only when captured under a defined workload and merged by known role. Revalidate thread safety and bounded buffers independently of the FFmpeg single-product setup.
4. Preserve product PGO configuration and dependency versions. Audit ARM Thumb interworking, branch-range thunks, EHABI and unwind coverage. Run supported functional, boot and crash checks before timing launch, first screen or content readiness, memory and steady responsiveness with separate training and final workloads. Never pool incompatible releases or manufacture a weighted call graph.

## Product matrix after that gate

| Arm | Approved product variant |
| --- | --- |
| W0 | Same-input product baseline without an Orderfile |
| W1 | Existing HQ Google Orderfile and confirmed current product generation inputs |
| W2 | Regenerated Google-compatible Orderfile using retained product phases and training scenarios |
| W3 | LLVM-native Orderfile with real Temporal profiles on the same approved training scenarios |
| W4 | DEV-qualified enhancement, included only if its actual linked layout and evidence differ from W3 |

Use the same frozen post-LTO closure for an isolated layout comparison where the supported linker permits it. Separate any compiler, linker, ThinLTO or PGO change into a declared compound comparison. Product transfer remains pending the matching current inputs, licensed workload access, and product review. Hold full WebEngine builds in this sprint.
