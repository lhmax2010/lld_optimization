# D1: EHABI correctness fix cost on identical saved component inputs

**Status: PARTIAL for fold semantics; size attribution PASS.** The same 169 original linker inputs used by T2 were replayed serially. All had a previously SHA-exact R0 result. R3 changed only the original GBS LLD invocation by adding `--icf=safe --print-icf-sections`; 169/169 R3 links succeeded. R1/R2 are the already saved EHABI-fixed LLD arms. No RPM or component was rebuilt.

R0→R1 had equal `.text`, `.ARM.exidx`, `.ARM.extab`, and PT_LOAD file/memory sums for every output. Thus R3−R0 and R2−R1 compare the same ICF request on the original and repaired linker respectively. They are separate within-linker comparisons; the raw ELF file byte difference between old/new linkers also includes linker-version metadata. All figures below are sums of the available **unstripped link outputs**, not RPM/image/PSS/performance savings.

| Component | Metric | Original LLD R3−R0 | EHABI-fixed LLD R2−R1 | Fix cost (bytes no longer saved) | Savings retained |
|---|---|---:|---:|---:|---:|
| GStreamer 1.24.11, 159 outputs | ELF bytes | −17,584 | −17,264 | 320 | 98.18% |
| | `.text` | −15,180 | −14,892 | 288 | 98.10% |
| | `.ARM.exidx` | −432 | −408 | 24 | 94.44% |
| | `.ARM.extab` | −1,440 | −1,440 | 0 | 100% |
| | PT_LOAD file bytes | −17,616 | −17,296 | 320 | 98.18% |
| | PT_LOAD memory bytes | −12,320 | −12,320 | 0 | 100% |
| Dali3 3.0.0, 10 outputs | ELF bytes | −223,808 | −171,056 | 52,752 | 76.43% |
| | `.text` | −120,364 | −72,820 | 47,544 | 60.50% |
| | `.ARM.exidx` | −13,832 | −8,632 | 5,200 | 62.41% |
| | `.ARM.extab` | −89,360 | −89,360 | 0 | 100% |
| | PT_LOAD file bytes | −223,812 | −171,060 | 52,752 | 76.43% |
| | PT_LOAD memory bytes | −225,284 | −172,036 | 53,248 | 76.36% |

The largest five per-output `.text` fix costs were Dali3 core 34,048 B, Dali3 GLES 10,216 B, Dali3 Vulkan 3,272 B, GStreamer playback 160 B, and GStreamer check 128 B. Exact per-output deltas and identities: [fix-cost.csv](fix-cost.csv). R3 log hashes: [r3-log-sha256.csv](r3-log-sha256.csv).

## Fold differences and concrete counterexamples

The original linker printed 104 GStreamer and 3,101 Dali3 `.text` removals; the fixed linker printed 101 and 2,454. Comparing each removed input object/section identity gives **3 and 647 original-only removals**, respectively, and **zero fixed-only removals**. The earlier named-symbol audit method was reapplied to R0→R3 and compared against R1→R2. It recovered **160 named original-only groups** in Dali3: **123 SAME and 37 DIFFERENT** under the existing output-EHABI signature audit. The remaining original-only section folds lack a unique named-function group, so D1 does **not** classify all 650 removed sections. D2 performs the input-level audit.

Five named **DIFFERENT** examples from the old-linker folds (full mangled function pairs and baseline addresses in [blocked-fold-examples.csv](blocked-fold-examples.csv)):

| ELF | Old-linker folded functions (abbreviated readable names) | EHABI difference |
|---|---|---|
| Dali3 application-normal | `AppEvent` shared-pointer destructor / `_M_destroy` | `CANTUNWIND` vs inline unwind |
| Dali3 GLES | `DeferredNativeImageResource` shared-pointer destructor / `_M_destroy` | `CANTUNWIND` vs inline unwind |
| Dali3 GLES | `NativeImageResourceDestructionResultCallback` shared-pointer `_M_destroy` / destructor | `CANTUNWIND` vs inline unwind |
| Dali3 Vulkan | `Image::GetFormat` / thunk to `CommandBuffer::GetAllocationCallbacks` | `CANTUNWIND` vs inline unwind |
| Dali3 Vulkan | thunk to `RenderTarget::GetAllocationCallbacks` / `NativeImageQueueTizenVulkan::GetHeight` | `CANTUNWIND` vs inline unwind |

The original linker merged these named functions despite different output unwind descriptions; the repaired linker kept them separate. This is a concrete static correctness defect in the old folding behavior. No ARM C++ exception program was run, so actual failure at runtime is **NOT_TESTED**. The named method does not independently prove all input `.ARM.extab`/personality/LSDA associations; those remain **NOT_VERIFIED** until D2.

Evidence commands: `relink_original_icf.py --root … --trace … --cwd … --target … --existing …`; `analyze_fix_cost.py --raw … --components … --csv … --summary …`; existing `audit_icf_ehabi_groups.py` and `icf_ehabi_audit.py` on the R0/R3 named groups. Full linker outputs, logs and temporary audit files remain local. No pre-fix mirror image result is inferred from these component inputs.
