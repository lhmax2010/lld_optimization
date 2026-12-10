# LLVM/LLD Comprehensive Optimization — Delivery Batch 01

Dates: 2026-12-08 to 2026-12-09. Target: Tizen ARMv7l/Thumb-2, LLVM/Clang/LLD 22.1.8. This batch uses separate local source trees, saved package/image evidence, and bounded diagnostics. No QuickBuild, device connection, business RPM rebuild, upstream submission or product rollout was performed. Formal source branches and patches remain isolated from other sessions.

## Delivery decision

| Task | Actual result | Decision |
|---|---|---|
| A — Guarded RELR | Current formal `tizen_base` HEAD `d690b3a182db27ea100b574c5b31c352ffc90aef` fetched; six-file patch applies cleanly in an independent tree and LLD build completed. Standard regression result recorded in [Task A report](task_a_relr/REPORT.md). | Local formal-branch review package; **not merged or product-default enabled**. |
| B — ARM EHABI ICF | Parent `2c661e1c3976c8108987e05049af5cafd665a18d`, separate from Tizen Safe ICF default policy; PREL31 guard, focused lit 6/6 and full standard suite 2,559 passed / 624 unsupported / 0 failed. | Independent correctness patch locally review-ready; Safe ICF default remains BLOCKED. |
| C — ThinLTO | Current `scm/meta/qb` master project configs match prior hash; default-off Base patch applies cleanly; 16/16 prior macro cases reused. [GStreamer ABI ledger](task_c_thinlto/ABI_RISK_LEDGER.md) records weak export loss. | Default-off support locally ready for config owner review; experimental Unified enable and product use BLOCKED. |
| D — HarfBuzz runtime binding | Same-input diagnostic re-link confirms ThinLTO backend helper references bind to `libgcc_s.so.1`/`GCC_3.5`; prior native path extracts `libgcc.a` members. Real-data QB analyzer positive/negative tests pass. | Treat as compatibility/possible resource change; no generic LLD symbol-resolution patch. |
| E — ARM ISA divide | 8 of 38 saved baseline ELF samples reference integer divide helpers. Fixed IR emits helper calls at Cortex-A9 baseline and `sdiv/udiv` only with `+hwdiv`. | Product SoC minimum-feature list UNKNOWN; no global ISA change. |
| F — Global Function Merging | Real HarfBuzz subset bitcode has hash candidates; controlled one-object codegen increases `.text` by 86,932 B and `.ARM.exidx` by 5,848 B. | No full-RPM expansion now; two-round linked net benefit and EHABI remain UNKNOWN. |
| G — LLVM runtimes | Saved image has GCC libgcc and separate libunwind; 2,352 of 2,838 indexed ELF directly need `libgcc_s.so.1`. | Runtime replacement BLOCKED on ARM EABI/softfp/GCC_3.5/EHABI contract. |
| H — Binary audit | Read-only CSV reporter selftested on 157 GStreamer and 2,838 RELR paired ELF; matrices distinguish research, review, merge and product levels. | Advisory engineering tool; no CI gate or product claim. |

## Observed optimization effects and limits

- Guarded RELR 1247737/1245047 headed-image pair: 1,329 newly RELR-enabled ELF; total paired ELF bytes −6,783,840 B; relocation sections −6,918,456 B. The downloadable image archive is **+117,941 B**, and Base environment drift limits whole-image attribution. On the earlier RPi4 A/B/A, geocoding target-library mapping PSS was **4,576→1,600 KiB (−65.03%)**. System PSS remained INCONCLUSIVE; the privilege integrity service discrepancy remains UNKNOWN/BLOCKED. This batch did not rerun device tests.
- Corrected ARM EHABI ICF on **old LWE 1.5.11** saved object graph: ELF −420,064 B and `.text` −81,152 B versus ICF-none. This is neither current LWE 1.6.0 nor a whole-image result; real exception/handler behavior still needs component verification.
- GStreamer 1.24.11 official-root ThinLTO: 157 paired ELF −107,556 B, `.text` −109,360 B ([attribution 2026-12-10: libgcc helper migration to dynamic imports, not ThinLTO optimization](../lld_libcall_static_binding_prototype_2026_12_10/REPORT.md)); main RPM **+3,304 B**, 13 runtime RPMs −188 B. The lost weak `libgstcuda` export prevents ABI PASS even though saved direct-consumer indexes show no import. Real ARM speed/memory NOT_TESTED.

## Formal handoff and stopping points

1. **LLD owner:** review Task A's formal-branch six-file patch and Task B's separate EHABI correctness patch. Neither changes product approval. For RELR, verify glibc/loader ABI, explicit override, special-link exclusions, OTA and security behavior on the actual target set. For ICF, run current-version component exception and unwind tests before considering the separate default-policy change.
2. **QB config owner:** review the ThinLTO Base default-off patch independently. Do not apply the Unified experiment switch before the actual worker macro state, rebuild set, package opt-outs and native public archives are frozen. GStreamer `libgstcuda` and HarfBuzz runtime dependency require component/ABI owner decisions.
3. **Research owners:** require complete SoC contract before ARM `+hwdiv`; linked net size and EHABI before Global Function Merging; ABI-closed private package test before runtime replacement. New ideas in the [capability matrix](CAPABILITY_MATRIX.md) remain E0 registrations, not active experiments.

[Delivery matrix](DELIVERY_MATRIX.md) gives the exact integration status. Per-task raw commands, hashes and limitations are in the task reports. **No task has been formally merged, authorized for targeted production enablement, or approved as a product default in this batch.**
