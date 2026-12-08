# Task E — Global Function Merging / CGData ARM32 feasibility

**Status:** minimal ARMv7l ELF implementation path confirmed; package expansion **NO-GO** on current evidence. This is LLVM `GlobalMergeFunctions`, not ordinary IR `MergeFunctions`, LLD ICF, or Machine Outliner.

LLVM 22.1.8 source `llvm/lib/CodeGen/GlobalMergeFunctions.cpp` implements hash-based function parameterization and wrapper thunks. `TargetPassConfig.cpp` has hidden `-enable-global-merge-func`; it is not enabled by this build's default pipeline. `CodeGenData.cpp` accepts ELF section names, and `llvm-cgdata` merges stable function maps. The standard tests found locally are AArch64/Darwin and AArch64 ThinLTO; this source check is **not** broad ARM32 platform qualification. Across modules, the documented CGData workflow needs a codegen-data-producing pass, `llvm-cgdata --merge`, and a subsequent codegen pass using that data, or a two-round ThinLTO configuration. No production profile or Tizen integration is present.

A copy of LLVM's `cgdata-merge-local.ll` was compiled with the existing LLVM 22.1.8 `llc` for `armv7a-unknown-linux-gnueabi`, Cortex-A8, Thumb-2, PIC. With `-enable-global-merge-func=true`, `f1.Tgm` and `f2.Tgm` helper instances and original wrapper functions were emitted. With the switch false, only original functions remained. With `-codegen-data-generate=true`, the ARM ELF object contained `__llvm_merge` (188 B); `llvm-cgdata --merge` and `--show` succeeded: one unique hash, two functions, two mergeable. Thus minimal ARM32 ELF data generation and local pass execution are **confirmed**. Cross-module performance and ABI correctness are **not** confirmed.

| This synthetic input | Pass off | Pass on | Delta |
|---|---:|---:|---:|
| PIC linked `.text` | 88 B | 96 B | +8 B |
| PIC linked `.ARM.exidx` | 24 B | 40 B | +16 B |
| PIC linked ELF | 2,056 B | 2,200 B | +144 B |

The generated helper thunks increase call/return and EHABI surface; the two helper bodies were not folded in this non-function-section sample. No size win was observed. The first shared-link attempt used non-PIC objects and was correctly rejected by LLD; the same two variants were rerun as PIC, with identical other flags. No timing or memory measurements were made, and no C++ exception, function-pointer identity, or consumer ABI test was performed. Do not infer that the pass is safe or profitable on Tizen packages. **Stop here:** no representative package, no broad patch, no global enablement. Reopen only if a specific product workload supplies a large mergeable cross-module cohort plus ABI/EHABI and call-cost tests.

Evidence: `raw/merge-local.ll`, `raw/off-pic.o`, `raw/on-pic.o`, `raw/off-pic.so`, `raw/on-pic.so`, `raw/on-cgdata.o`, `raw/merged.cgdata`, link logs and `raw/cgdata-show.log`.
