# R6 L1 — ARM EHABI/ICF on fixed LLVM main

**Status: PASS for upstream reproduction and local patch regression; evidence E4.** This is an offline compiler/linker and user-mode QEMU result, not package, image, or real-device approval. No upstream issue, PR, review, or Gerrit change was submitted.

## Fixed source and resource gate

Public llvm-project main was fixed at [`3acf22533a7a15b46e50497da72d27ef2c868ff4`](https://github.com/llvm/llvm-project/commit/3acf22533a7a15b46e50497da72d27ef2c868ff4), committed **2026-12-10 11:48:25 UTC**. The commit-pinned public source archive SHA-256 was `f3a3afc9d63c3eed56536fd9035ca4c42f48653ac868865cfdf08be2765a2843`. The local `ld.lld --version` was `LLD 24.0.0`. Initial NVMe free space exceeded 190 GiB and `MemAvailable` exceeded 13 GiB; no second heavy build ran concurrently. CMake/Ninja built `lld` and tools needed by `check-lld`, with ARM, AArch64 and X86 targets, Release, assertions, build `-j4`, lit `-j2`. Source, build trees, binaries and full logs remain on local NVMe.

The main source's [ICF.cpp](https://github.com/llvm/llvm-project/blob/3acf22533a7a15b46e50497da72d27ef2c868ff4/lld/ELF/ICF.cpp) still has the `.eh_frame`/LSDA exclusion but no ARM `.ARM.exidx`/`.ARM.extab` equivalence signature. This source observation is confirmed by the functional result below.

## Same-input functional result

The saved H1 ARMv7 Thumb-2 objects and Clang `-###` final linker argv were reused. Before any main-link comparison, the saved Tizen linker replay reproduced the original executable SHA-256 **exactly**: `bb3962a03a009a57714ada0895eeb8d45849d6be975b31257e8cdae1038dcdb0`. Excluded samples: **0/1**. The object SHAs were `2d999171549b3631f6f4f7d80928eef1463d18bda523ba9f45ebd4c2b3fa2ed6` and `f7a4dc32dbfdf4d4b60b7158f8a4190bc43591d5a8ac436a753b9717063c896a`. Every following link changed only the linker binary. The QEMU user-mode run used the previously saved target loader/libc and `cortex-a9`.

| Linker | SHA-256 prefix | ELF bytes | Catch path | Terminate path | Cancel/destructor path |
|---|---|---:|---|---|---|
| Fixed Tizen R0 | `393980111aab` | 13,276 | `CATCH=11,11`, exit 89 | exit 86 | `CANCEL=1,1`, exit 0 |
| LLVM main unpatched | `8743c202f8c6` | 13,292 | **`CATCH=11,11`, exit 89** | exit 86 | `CANCEL=1,1`, exit 0 |
| Main + conservative formal port | `80169b722627` | 13,356 | `CATCH=11,22`, exit 0 | exit 86 | `CANCEL=1,1`, exit 0 |
| Main + v2 port | `04db7446f7ee` | 13,324 | `CATCH=11,22`, exit 0 | exit 86 | `CANCEL=1,1`, exit 0 |

The unpatched main linker assigned `catch_int` and `catch_long` the same code address. It also folded all **5/5** synthetic EHABI-negative pairs under **both** Safe ICF and All ICF. Both patched variants retained all 5/5 pairs in both modes. The five cases distinguish typeinfo relocation target, personality target, LSDA content, nonzero exidx implicit addend and `SHT_RELA` exidx relocation. Positive identical-descriptor and non-ARM ICF controls passed in standard lit. QEMU verifies these narrow exception paths only; it says nothing about target-device performance or complete EHABI behavior.

## Standard regression

| Build | Discovered | Passed | Failed | Unsupported |
|---|---:|---:|---:|---:|
| Unpatched main | 3,313 | 2,645 | 0 | 668 |
| Main + formal port and three new tests | 3,316 | 2,648 | 0 | 668 |
| Main + v2 port and three new tests | 3,316 | 2,648 | 0 | 668 |

The formal and v2 runs included the ARM descriptor, five-pair negative, and x86 boundary lit files. The unpatched negative test was separately run and failed as intended on `unsafe fold: type_a, type_b`; direct symbol-address inspection then confirmed all five folds in both ICF modes. Full local log SHA-256: unpatched `b1bcf1dbf53a3cd5b4ddfd9c40c63603a929b9a80926e4290b91098fb6ba6d78`; formal `269f129afcdd796e9a80e00a48dcb8e29c1977378b5a5b4d0645947f3d95d194`; v2 `a29ddda4c451f9e9d751e6013680ac477de6ffc7cf8d0f231a7a175f2f14ccbb`. Full local probe log SHA-256: `f09bc2f9d0d3eb702f296d122b9b9362d0bae003584e4effd79c98a1bb44dc32`.

## Port changes and duplicate search

The original 22.1.8 [formal patch](../ehabi_icf_fix/arm-ehabi-icf-correctness.patch) applied five `ICF.cpp` hunks with offsets/fuzz; its last `ICF::run()` hunk conflicted because current main collects eligible sections in parallel chunks. [Main formal port](main-formal-port.patch) adds the same ARM eligibility guard inside that parallel loop. The original [v2 patch](../ehabi_icf_v2_2026_12_11/ehabi-icf-v2.patch) applied to the staged formal source with offsets/fuzz. [Main v2 port](main-v2-port.patch) includes the five negative cases and an explicit check for nonzero implicit addend in the exidx first word; this restores the previously tested v2 hardening context, which the original diff's fuzzy hunk did not carry into the main port. Neither original patch file was modified. These are candidate source ports, not an upstream-ready review conclusion.

Bounded public GitHub issue/PR search terms were `repo:llvm/llvm-project ICF ARM.exidx`, `repo:llvm/llvm-project ICF ARM.extab`, and `repo:llvm/llvm-project EHABI identical code folding`. The first returned [#31961](https://github.com/llvm/llvm-project/issues/31961) (section-order segfault), [#42586](https://github.com/llvm/llvm-project/issues/42586) (objcopy partition exidx issue), [#90007](https://github.com/llvm/llvm-project/pull/90007) and [#92005](https://github.com/llvm/llvm-project/pull/92005) (noncontiguous-region work/revert); none describes this exception-handler equivalence defect. The other two searches found no directly matching report. This is a bounded indexed search, not proof that no duplicate exists.

## Reproducer and gate interpretation

[Draft issue text](UPSTREAM_DRAFT.md), [synthetic C++/C sources](reproducer/ehabi_icf_probe.cpp), [ARM negative assembly](reproducer/arm-icf-ehabi-negative.s), two synthetic input helpers, and [replay script](run_main_probe.py) are ready for review but **not submitted**. The task simultaneously forbids external uploads and requests each task's research-repository push. I interpret the former as forbidding upstream submissions and private/raw-data upload; only this sanitized research report, public-source patches and synthetic reproducer are pushed as explicitly requested. No private host paths, device identifiers, or product binaries are included.

The next gate is maintainer review of the main port's thread safety and EHABI semantic coverage, followed by representative component relinks and exception tests before any formal upstream submission. Suggested matrix edit: record this as a reproduced mainline correctness issue with local regression pass; keep product adoption BLOCKED pending component and device evidence.
