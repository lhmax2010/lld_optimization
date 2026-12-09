# Task A — Guarded RELR formal-branch local review package

**Local validation: PASS. Formal merge/product default: NO.** The six-file patch is applied only in this independent source tree; neither Gerrit nor QuickBuild was started.

## Branch and patch identity

On 2026-12-08, `git fetch` of `ssh://review.tizen.org/platform/upstream/llvm` returned formal `tizen_base` HEAD **`d690b3a182db27ea100b574c5b31c352ffc90aef`** and `sandbox/liushanshan/lld` HEAD **`084458e8ac61aadd4b51cd22469f82d2bb2bfeb0`**. Their merge base is `61ef5d31ca91025c414c748477bef0c64ddfa67c`; sandbox has three unique commits and tizen_base five. `git diff --name-only` between heads under `lld/ELF` and `lld/test/ELF` returned zero files, but the branches are **not the same branch or toolchain snapshot**. Previous `2c661e1c` is the experimental parent, not the formal integration target.

The existing Guarded RELR change `experiments/guarded_relr_image_validation/1245047/raw/local-guarded-relr.patch` applied cleanly to a dedicated `delivery-relr` branch at the formal HEAD. `formal-relr.patch` contains five LLD source files and one lit test, 174 insertions/7 deletions, SHA-256 `b683e10c4dfbfbf29d1f5a506387e3404c934e9f21befbc4ac403f9252da82ef`. `git diff --check` passed. [Review message](REVIEW_MESSAGE.txt) is ready to paste into a code-review submission; this task did not submit it.

## Actual build and regression

Independent Release/assertions-on CMake build, `LLVM_ENABLE_PROJECTS=lld`, targets `ARM;AArch64;X86`, tests enabled, host GCC/G++ executables `/usr/bin/gcc` and `/usr/bin/g++`. All build outputs are in `build/`. The exact generated command graph is retained there; shell command:

```sh
/usr/bin/time -v -o build-resource.txt ninja -C build -j4 lld llvm-mc llvm-readelf FileCheck > build.log 2>&1
/usr/bin/time -v -o check-lld-resource.txt ninja -C build -j2 check-lld > check-lld.log 2>&1
build/bin/llvm-lit -v source/lld/test/ELF/tizen-arm-default-relr.s > focused-lit.log 2>&1
```

| Check | Actual result |
|---|---|
| LLD and helper build | PASS; exit 0; wall 20:54, `time -v` maximum resident set 2,284,960 KiB for the command tree. |
| Built linker identity | `LLD 22.1.8 (ssh://review.tizen.org/platform/upstream/llvm d690b3a182db27ea100b574c5b31c352ffc90aef)`; `build/bin/ld.lld` SHA-256 `5e0832106e2901abab14acde5327828aad4ad8a8602c290c49c6f150b2b0d0ce`. The version string identifies source HEAD, while patch identity is separately recorded above. |
| Focused Guarded RELR lit | PASS 1/1 after helper tools were built. An earlier direct lit invocation before `count` existed failed at test setup, not at link/test semantics; both logs are retained in the local worktree, with the final successful result in `focused-lit.log`. |
| Standard `check-lld` | **PASS: 2,557 passed, 624 unsupported, 0 failed, 3,181 discovered.** Test runtime 45.11 s; overall command wall 3:55.80, max RSS 922,596 KiB while building additional test helpers. Exit 0. |

The standard suite includes the new lit test. No Parent control was needed for a failing case because there was no failing case in the independent formal-branch configuration. ARM target code was linked and inspected by lit; no ARM runtime was executed in this batch.

## Guard behavior and rollback

The default only considers **ELF32 little-endian ARM ordinary shared links** after `--as-needed` liveness. A retained `libc.so.6` must itself need `ld-linux.so.3` and define `GLIBC_ABI_DT_RELR`. The linker adds that version need only if a RELR section is actually required. It leaves explicit `-z pack-relative-relocs`, `-z nopack-relative-relocs`, legacy packing options and Android choices to their existing precedence. PIE, relocatable output, custom script/layout, nonstandard dynamic loader, emit-relocs, nmagic/omagic, partitioned and other guarded special links are excluded. The lit test covers positive, no-relocation, old/incompatible libc, dropped `--as-needed` libc, explicit controls, Android options, PIE, custom script, emit-relocs and `-r` cases.

Rollback for a controlled experiment is to restore the prior LLD build/package or pass the explicit no-pack choice on the affected link; for a deployed image it also requires the matching non-RELR package/image and normal product rollback procedure. An opt-out alone is not a substitute for verifying the loader and already shipped binaries.

## Existing benefit evidence and release gates

The previous headed ARMv7l image pair recorded 1,329 new RELR ELF, paired ELF sum **−6,783,840 B** and dynamic relocation sections **−6,918,456 B**; the downloadable archive was **+117,941 B**, and some Base environment inputs differed. The earlier RPi4 A/B/A target-library mapping PSS for `libgeocoding` was **4,576→1,600 KiB, −65.03%**. System PSS remained INCONCLUSIVE. These are reused observations, not new tests or a strict whole-image single-variable effect. The security integrity service discrepancy remains UNKNOWN/BLOCKED.

**Review readiness:** local patch, independent formal-branch build and full LLD regression are complete. **Product readiness:** BLOCKED pending code review, exact production loader/glibc and all device profiles, explicit option and special-target audit, OTA/rollback, business and security gates, and matched image validation. No product default is approved by this report.
