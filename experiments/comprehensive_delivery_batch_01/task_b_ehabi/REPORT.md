# Task B — ARM EHABI ICF correctness, separate from default policy

**Local build and standard regression: PASS. Formal merge/product default: NO.** One independent LLD correctness patch on Tizen experimental Parent `2c661e1c3976c8108987e05049af5cafd665a18d`, with no Safe ICF default-enable change. No ARM exception program, business RPM, QuickBuild or device was run.

## Source and failure mechanism

The Parent, Safe ICF downstream and current formal `tizen_base` have the same `lld/ELF/ICF.cpp` SHA-256 `f46336c74930c179a0631eb38e82ea9512d7419f7fee3c45320bff95faf66a70`; the downstream Safe ICF policy only changes the default path in `Driver.cpp`. The independent correctness patch applies cleanly even against the current formal source tree, but this task **built the Parent-based independent tree**, not a combined RELR/ICF source tree.

Original ICF only compared code bytes and ordinary relocation relationships. ARM `.ARM.exidx` sections are associated via `SHF_LINK_ORDER`/`dependentSections`, then discarded with a folded code section; `.eh_frame`/LSDA has its own protection but that does not cover ARM EHABI. The previous synthetic evidence showed different inline unwind/extab records could be lost. The PREL31 boundary regression exposed a further issue: identical code and unwind word can still describe different unwind **ranges** when the exidx first-word implicit ARM REL addend or target symbol offset is nonzero.

## Conservative patch

`ehabi-correctness.patch` (SHA-256 `9cbf16c3f8b9d5676ac39bcdc60e59f6697414d89fe6938b2aa1eb1dda12170b`) changes `lld/ELF/ICF.cpp` and adds three standard lit tests; `git diff --check` passed. It accepts one linked exidx entry only when the first-word `R_ARM_PREL31` points to the start of its code section and the second word is CANTUNWIND or simple inline unwind. It compares the unwind word and `R_ARM_NONE` personality symbol identity. Missing exidx is treated as linker-generated CANTUNWIND. Multiple entries, `.ARM.extab` references, non-REL/unknown relocation shapes and nonzero PREL31 symbol offset or implicit addend are conservatively made unique. Non-ARM behavior remains the previous ICF behavior. This sacrifices some possible legal folds to avoid an unproved personality/handler/LSDA equivalence claim; it does not change C++ ABI or ICF defaults.

Tests cover same/different descriptor, CANTUNWIND versus unwind, extab/personality, PREL31 section-start, `--icf=safe`, `--icf=all`, existing ARM exidx behavior and x86-64 boundary. [Review message](REVIEW_MESSAGE.txt) separates this correctness change from Tizen's policy proposal.

## Independent regression record

Independent CMake configuration: Release, assertions ON, `LLVM_ENABLE_PROJECTS=lld`, ARM/AArch64/X86 targets, tests ON; host compiler `/usr/bin/gcc`/`/usr/bin/g++`. `build/compile_commands.json` shows this task's own `source/lld/ELF/ICF.cpp` path. `build/` and all logs are local to this task. The first controlled `-j2` build was intentionally interrupted after 1,406/2,181 steps to continue at `-j4` from existing objects; it was **not** a compile failure. The successful continuation took 16:00.81 wall time and recorded 2,284,884 KiB maximum resident set size for its process tree. Actual commands:

```sh
/usr/bin/time -v -o build-j4-resource.txt ninja -C build -j4 lld llvm-mc llvm-readelf FileCheck >> build.log 2>&1
build/bin/llvm-lit -v -j1 source/lld/test/ELF/arm-icf-ehabi-descriptors.s source/lld/test/ELF/arm-icf-exidx-start-offset.s source/lld/test/ELF/icf-ehabi-non-arm.s source/lld/test/ELF/arm-icf-exidx.s source/lld/test/ELF/arm-bl-v6.s source/lld/test/ELF/arm-thunk-multipass-plt.s > focused-lit.log 2>&1
/usr/bin/time -v -o check-lld-rerun-resource.txt build/bin/llvm-lit -sv -j4 build/tools/lld/test > check-lld-rerun.log 2>&1
```

| Check | Result |
|---|---|
| Build `lld llvm-mc llvm-readelf FileCheck` | **PASS**; final `-j4` exit 0. |
| Focused ARM EHABI, PREL31, existing exidx, two prior downstream failures and non-ARM lit | **PASS 6/6**, including Safe/All ICF assertions within the ARM tests. |
| Standard LLD test directory, same configured `check-lld` suite | **PASS: 2,559 passed, 624 unsupported, 0 failed, 3,183 discovered** with `llvm-lit -sv -j4`; test time 396.80 s, command wall 6:42.09, max RSS 602,612 KiB. |
| Built LLD identity/hash | `LLD 22.1.8`, Parent SHA in version string; actual binary SHA-256 `7ed961ee90d1bbd6e7ac39f96644145876f08ebd6178ca267e9fdda7fb3b7ac5`. Version string includes the older source-directory name inherited from CMake metadata; compile commands establish this independent source path. |

The first `ninja check-lld` invocation built the missing helper tools but its parallel lit run exposed a **new test syntax error**: lit's internal shell does not accept `{ echo ...; }` in the PREL31 test. It was stopped at ~90% after that one syntax failure; no test expectations were weakened. The test now uses explicit `sh -ec` to preserve the same link and no-fold assertions. The focused six tests and complete 3,183-test rerun passed. Both initial and corrected logs are retained, so the failed first attempt is visible rather than omitted. The lower `-j4` lit concurrency also avoided unnecessary I/O pressure on the shared workstation.

The two failures in the earlier **downstream default-on** suite, `ELF/arm-bl-v6.s` and `ELF/arm-thunk-multipass-plt.s`, test ARMv6 long-range thunk ISA/placement and PLT thunk multi-pass relocation restoration, respectively. They were reproduced in the previous same-configuration Parent control without this EHABI patch. **Both pass in this independent default-off configuration**, focused and full suite. This supports separation of the generic correctness patch from the Tizen default policy; it does not certify the downstream policy.

## Value and remaining gates

The previous controlled re-link of saved **LWE 1.5.11** objects with the corrected guard retained **−420,064 B ELF** and **−81,152 B `.text`** versus ICF-none. That comparison used the old object graph and is not current LWE 1.6.0, final RPM, system PSS or runtime performance. The previous patch allowed more folds and had a smaller ELF, but lost EHABI distinctions. A current-version representative component re-link, C++ exception/handler/LSDA execution and actual link-resource measurement remain separate gates. **Independent correctness review readiness: PASS. Tizen Safe ICF default policy: BLOCKED.** No formal review submission or merge was performed.
