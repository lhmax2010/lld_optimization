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

## L5 — explicit `-lgcc` boundary fix (R6)

**Status: PARTIAL; evidence E3 for five exact relinks, E2 for local Clang build and Driver regression.** This is a follow-up to C1, not a new RPM or device experiment. The previous implementation searched the entire accumulated linker argv for `-lgcc`; a user's explicit `-lgcc` could therefore suppress the opt-in group silently. The [updated complete patch](clang-shared-libgcc-helpers-l5.patch) passes one explicit insertion-state flag through the Linux GNU linker driver's two generated runtime-library calls around `-lc`. It no longer treats user linker arguments as evidence of a prior driver insertion. If another caller requests this option without supplying a driver-generated boundary, it emits a warning and skips injection. Default-off, ARM ELF, dynamic-link and explicit opt-out guards remain unchanged. The [updated lit test](lit/clang-shared-libgcc-helpers-l5.c) checks both a direct user `-lgcc` and `-Wl,-lgcc`, each followed by exactly one driver-generated group.

The local LLVM/Clang 22.1.8 incremental build finished with **exit 0**, 870 Ninja steps, `-j4`, 13:07 wall time and 2,250,908 KiB maximum RSS reported by the outer timed command (not a process-tree peak). New Clang SHA-256: `12303a7e871f9a5e21d4a5a466dc01cdc5b01826d65177de17e21693cbfe7eff`. The focused lit test passed **1/1**. The entire `clang/test/Driver` run discovered **1,403**, with **36 failures**, exactly the same 36 test names as C1; no new or resolved failures. A verbose rerun classified 35 direct exit-127 failures as unavailable auxiliary executables and one HIP zlib test as a FileCheck failure caused by the missing `clang-offload-bundler` executable. This Clang-only environment is insufficient for an all-green standard Driver suite.

The frozen five-target replay then verified **5/5** unchanged default driver argv, **5/5** single four-token Candidate insertion, **5/5** R0 SHA exact against the original ELF, and **5/5** Candidate ELF SHA exact against C1/O1 R1. The result CSV SHA-256 is `3b2051bcc588f4ee106567427f47aaaa20d8c3126c20df2b102fde3839b81212`; it is identical to C1's five-target result CSV. Build, focused lit, full Driver, verbose failure and replay raw logs remain local; their SHA-256 values are respectively `b1a1ef9a70d232dff6271e528af5e35a114b6fcdef65a9324347539abef94047`, `421dae08b7c3685e4797c7bf8f7946d69ce6d16d7e3f2c1dce5b54d9f00f5c73`, `657f31261d2439ee281467b587b8f5aab0c6593e3476db3e417f6b70bee26cb0`, and `db44bc686cd0aa3a2806bba468ef2822bbb744299709d63afb03ec4d1e38fcf1`.

### Gate interpretation and remaining work

“Check only the driver-generated span” is implemented by explicit state owned by the GNU linker driver, not by trying to infer provenance from identical `-lgcc` strings. The warning covers callers where that state is unavailable; no warning is needed for an explicit user `-lgcc` when the generated boundary is known. The five exact relinks show this boundary repair preserves C1's target output, but do not establish package-wide or runtime compatibility. For review, rerun the standard Driver suite in a complete toolchain test build and test package-level argv for uncommon explicit runtime-library options. **PM/HQ edit suggestion:** retain C1/L5 as a default-off driver prototype with an exact five-target replay; do not label the 36 baseline environment failures as candidate regressions or the static byte result as PSS. No HQ or matrix file was modified.

## L6

### L6 all-green

**PASS.** Ninja built `llvm-dis` and `llvm-objcopy` in the existing
LLVM 22.1.8 build tree at `d690b3a`. The compiler path, lit
configuration and auxiliary tools were identical for the two runs.
Both arms ran the same 1,402 Driver tests. The additional option-specific
test ran separately with L6 as it exercises the new option.

| Driver run | Discovered | PASS | FAIL | XFAIL | Unsupported |
|---|---:|---:|---:|---:|---:|
| Baseline shared set | 1,402 | 1,227 | 0 | 1 | 174 |
| L6 shared set | 1,402 | 1,227 | 0 | 1 | 174 |
| L6 option test | 1 | 1 | 0 | 0 | 0 |

The seven prior failures are resolved on both arms. Zero tests that
passed on Baseline failed on L6, and the L6-specific test passed 1/1.
The saved Clang hashes were verified and the build tree retains the L6
binary. [Counts and SHA-256](l6-all-green.json) · [Repeatable command](l6_all_green.sh)

### Step 1. Driver suite with the restored auxiliary tools

The single Ninja repair round built `clang-linker-wrapper`,
`clang-offload-bundler`, `llvm-ar`, `llvm-lto`, `llvm-lto2`,
`llvm-objdump`, `llvm-offload-binary`, `llvm-profdata`, `llvm-readobj`,
`obj2yaml`, `split-file`, and `yaml2obj` in the original LLVM 22.1.8 build
from `d690b3a`. Both full Driver runs used this build tree and the same lit
configuration. The Baseline compiler was rebuilt with the L5 patch reversed.
The L5 compiler retained its recorded SHA-256.

| Driver build | Discovered | PASS | FAIL | XFAIL | Unsupported |
|---|---:|---:|---:|---:|---:|
| Baseline | 1,402 | 1,220 | 7 | 1 | 174 |
| L5 | 1,403 | 1,221 | 7 | 1 | 174 |

**Regression gate PASS, zero new failures.** The all-green goal remains
unmet. Each of the seven failures occurs in both runs with the same
first missing tool and without the opt-in flag. The repair exposed two
further missing executables. This run used the one permitted repair round.

| Test | Root cause in both runs |
|---|---|
| arm-float-abi-lto.c | `llvm-dis` missing |
| clang-offload-bundler.c | `llvm-objcopy` missing |
| clang-offload-bundler-asserts-on.c | Bundler cannot find `llvm-objcopy` |
| clang-offload-bundler-standardize.c | Bundler cannot find `llvm-objcopy` |
| clang-offload-bundler-zlib.c | Bundler cannot find `llvm-objcopy`, then FileCheck fails |
| fat-archive-unbundle-ext.c | Bundler cannot find `llvm-objcopy` |
| hip-offload-compress-zlib.hip | Bundler cannot find `llvm-objcopy`, then FileCheck fails |

[Same-configuration Driver result and lit JSON hashes](l6-driver-l5-comparison.json)

### Step 2. Boundary matrix and L6 correction

The matrix compares 112 flag-off/flag-on pairs across ARM, Thumb, AArch64,
and x86-64 with both Clang drivers. It checks the complete final linker
argv and distinguishes a user `-lgcc` from the first generated archive.
Both invocations use the same explicit path to the saved local LLD.
An initial harness invocation with `-fuse-ld=lld` found no LLD on the host
PATH and produced no usable matrix.

L5 passed 108/112 pairs. Its four failures were the ARM and Thumb cases
with each driver and `-Wl,-Bstatic`. That flag makes the library search
archive-only at the insertion point, even in a link that can produce a
dynamic binary. L5 still inserted `-lgcc_s` there. L6 checks the
effective library search state at the first generated archive, including
the GNU-style aliases and nested push/pop state, before it considers
inserting the four helper tokens. The focused test also checks that
insertion resumes if the user restores dynamic search first.

**L6 matrix 112 PASS, 0 FAIL.** Focused lit passed 1/1. The repeat full
Driver suite again returned Baseline 1,220 PASS and 7 FAIL, and L6 1,221
PASS and 7 FAIL. The seven missing-tool causes match Step 1 with zero new
failures. The one environment repair round remains the one recorded there.

Clang L6 SHA-256
`154577b8ae4be566cbe7a4d0949b15f0e64a08352e3637885756ccae835440da`.
Incremental build log SHA-256
`959b869d523f3d5e474226db5e2399c0e856d2e9da363dc415be360dcf90f728`.
Focused lit log SHA-256
`09eb87647727ae9cade85fab771eb2eb4eaf9f398d1df7313e077909f28e77ed`.
[L5 matrix](l5-boundary-matrix.csv) · [L6 matrix](l6-boundary-matrix.csv) ·
[Driver comparison](l6-driver-comparison.json) ·
[L6 patch replacing 08b](../../patches/08c-clang-fshared-libgcc-helpers-l6.patch)

### Step 3. Saved GStreamer and gRPC link command replay

The replay ran the same saved driver commands through the local L6
driver inside a read-only view of each target root. Both runs use
`-###`. The test compares individual tokens, including the order of any
user-supplied options, then checks insertion immediately before the first
generated `-lgcc`. The 157 GStreamer jobs are the C driver subset of the
D6b package. The saved gRPC 24 DSO jobs comprise 13 C and 11 C++ driver
invocations. The replay preserves each recorded driver mode. The
GStreamer D6b inputs already have their spec-provided helper group.
The comparison measures one additional L6 group with the opt-in flag.

| Saved package inputs | Jobs | Exact off argv and expected on difference | FAIL | Expected option-on delta |
|---|---:|---:|---:|---:|
| GStreamer D6b C | 157 | 157 | 0 | 157 |
| gRPC D-13a | 24 | 23 | 1 | 24 |
| Total | 181 | 180 | 1 | 181 |

The single strict FAIL is `libgrpc.so.51.0.0`. The archived LLD execve
contains only an `@/tmp/response-*.txt` argument. The original response
file was removed. The saved CMake driver input and its object response
file still let L6 generate the baseline and option-on expanded commands.
Those commands differ by the expected four tokens. The archived original
LLD token sequence cannot be certified for that target. No linker was
invoked during this step.
[Replay table](l6-replay.csv) · [Summary and raw evidence hash](l6-replay-summary.json)
