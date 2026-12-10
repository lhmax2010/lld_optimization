# C1 — opt-in ARM Clang driver option for shared libgcc helpers

**Status: PARTIAL. Evidence E3 for five exact target relinks; E2 for local Clang build and Driver lit comparison.** The Clang 22.1.8 option prototype builds and the five frozen GStreamer targets reproduce the prior O1 R1 outputs byte for byte. The full Driver suite has **36 failures on both sides** in this Clang-only test-tool configuration, so standard regression is not clean. No RPM, device, GBS, QuickBuild or product toolchain was changed.

## Gate interpretation and implementation

The new name is `-fshared-libgcc-helpers`, with `-fno-shared-libgcc-helpers` as an explicit override. It is **off by default**. On a dynamic ARM or Thumb ELF link using libgcc, it inserts `--push-state --as-needed -lgcc_s --pop-state` immediately before the first driver-generated `-lgcc`. It does nothing for static, static PIE, `-static-libgcc`, `-nostdlib`, `-nodefaultlibs`, compiler-rt runtime selection, or non-ARM targets. The patch touches only Clang's driver option table, `AddLibgcc`, and one Driver lit test; it does not modify LLVM optimization passes or LLD. [Patch](clang-shared-libgcc-helpers.patch) and [standalone lit copy](lit/clang-shared-libgcc-helpers.c) are reviewable here.

One Linux link command calls `AddLibgcc` on both sides of `-lc`. The first prototype inserted the helper group twice and failed the strict final-argv gate. The final patch checks the accumulated linker argv and inserts only before the first archive. The focused lit test now checks this. The local source was LLVM/Clang **22.1.8** at commit `d690b3a182db27ea100b574c5b31c352ffc90aef`; no MLGO option or code path was used. The local baseline Clang was configured with default linker `lld` after an initial dry run showed that the unaligned CMake default selected GNU `ld`. This aligns the baseline driver with the saved Tizen invocation; it is **not** a Candidate-only variable. To execute the saved command, the newly built Clang was read-only bind mounted into an isolated target-root view; host x86 runtime libraries were exposed separately. The saved GBS compiler and LLD binaries were not replaced.

`FileCheck`, `count`, `not`, and `llvm-config` were built only as lit support tools. “Build only Clang” is interpreted as not building/packaging a replacement LLD or LLVM distribution. The original **LLD 22.1.8**, SHA-256 `16ca0f9ba691a4cd96e61bed60b3655dad146293b89a58778b61a6f58bf8309d`, performed every target relink. The original target Clang SHA-256 was `a4503090eb8ae65bf9a26778cfb38d962b2ce719c79ed5385a888940835cf92a`; the locally built Candidate Clang SHA-256 is `ab430f09aff0cd6dea139b38f433387192a21277a2d75fcc7326e6edc0659c72`.

## Five exact final-link checks

The [replay script](replay_five.py) uses the saved Clang driver argv, runs `-###` without and with the new option, and checks that final LLD argv differ by **exactly four tokens** at the first `-lgcc`. It then checks R0 against each frozen original SHA before relinking R1 with the original LLD. [Results](five-relinks.csv): **5/5** default driver argv equal saved argv, **5/5** one-variable Candidate argv, **5/5** R0 SHA exact, and **5/5** Candidate SHA exactly equal the saved O1 R1 SHA. This byte identity covers `.text`, PT_LOAD, dynamic imports and ordered `DT_NEEDED` for those five outputs, including the no-new-NEEDED behavior previously validated in G2r3. It does not extrapolate to every package or runtime path. Raw `-###` and linker logs/binaries remain local; the local result CSV SHA-256 is `3b2051bcc588f4ee106567427f47aaaa20d8c3126c20df2b102fde3839b81212`.

## Driver regression

| Same-source Driver suite | Baseline | Candidate |
|---|---:|---:|
| Discovered | 1,402 | 1,403 |
| Passed | 1,191 | 1,192 |
| Failed | 36 | 36 |
| Unsupported | 174 | 174 |
| Expected failures | 1 | 1 |
| New failing test names | — | **0** |

The one additional passing test is the new [ARM/Thumb and opt-out lit test](lit/clang-shared-libgcc-helpers.c). The preexisting 36 failing names and raw-log SHA-256 are in [driver comparison](driver-comparison.json); none resolved or newly failed. This Clang-only build did not provide all auxiliary tools that the full Driver suite probes, and the baseline already failed; the result supports **no new failure in this environment**, not an all-green standard regression. The focused new test passed 1/1. Raw full logs stay local. Candidate incremental build log SHA-256: `b28b9bff6522e83a8890cbdf99867868f08cd4c66a32211c791f1036fd4dcdf6`.

## Remaining work and PM/HQ edit suggestions

Before formal platform use, run the complete standard Driver suite in the full supported toolchain build, verify package-level compile argv and ABI across a larger package set, and review dynamic-linker/library search behavior for uncommon `-Wl` or manual `-lgcc` inputs. Keep the option off by default and ARM ELF only. Record C1 as a **working Clang prototype with five exact relinks and zero new Driver failures**, not as a deployed Tizen optimization or device PSS/performance result. No matrix or HQ file was changed.
