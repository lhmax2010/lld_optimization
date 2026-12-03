# GC Sections: enlightenment AArch64 package retry admission

**Status: BLOCKED — the exact failed-package build context is not exposed for a controlled retry. No QuickBuild was triggered and no `%check` was rerun.** Checked on 2026-12-02 (America/Los_Angeles).

## Original failure and identity

QuickBuild [1246354](https://quickbuild.tizen.org/build/1246354/overview) failed because its [AArch64 child 1246359](https://quickbuild.tizen.org/build/1246359/overview) failed. The [published GBS report](https://quickbuild.tizen.org/download/1246354/html/GBS%20Reports@%5E@standard-aarch64/index.html) records 1,023 packages: 1,016 succeeded, **one build error (`enlightenment`)**, and six dependency-expansion errors requiring `enlightenment`. The 1,617-test `%check` failure and source-level timing mechanism were established in the [prior convergence report](../convergence/REPORT.md). That report found the same enlightenment source payload as the comparison build, but 105/265 build-dependency NEVRs differed; it did not capture the failed run's trace or final link process.

The exact packaged candidate LLVM RPM is `llvm-22.1.8-3.1.aarch64`, VCS `platform/upstream/llvm#83fc3e2a800afcbf298ecf13e870a3a74dc546e9`, RPM SHA-256 `66306bac8953e4623303daf073e4645ecc72c1824f6e5fc0e407d1a5f10491c1`; its packaged `/usr/bin/lld` SHA-256 is `934fa13977bccf17304b30e2f8b70a8de4dc1cd06220c611b16ddb11d0bcc024`. These identify a published RPM, **not** the executed final linker process. The final argv, any `@response` file, actual executable path/hash and section-GC deletion list remain **UNKNOWN**. See `llvm-identity.json`.

## Direct package-retry check

The authenticated QuickBuild overview, child step status and GBS report show no per-package retry action. The original TRIGGER configuration's run form exposes `Full` and `Partial`, but its **Build Package List** help describes a list of *modified Git paths and commit IDs*; it is not a documented `enlightenment`-only binary selector. With `Snapshot Number` selected, the available Unified snapshots are `20261125.124025`, `20261127.023012` and `20261201.022643`; the failed `20261202.093300` snapshot is **not selectable**. Thus submitting a `Partial` run from this form would not establish reuse of the exact 1246354 source and 265-package dependency context, and could rebuild more than the failed package. No form was submitted. This is a conclusion about the **visible UI**, not proof that QuickBuild administrators lack a server-side package-retry mechanism. `quickbuild-run-form.json` and `gbs-aarch64-report.html` preserve the read-only observations.

The local host is x86_64. `gbs` exists, but the registered AArch64 binfmt interpreter points to missing `/usr/bin/qemu-aarch64-binfmt`; neither `qemu-aarch64` nor `qemu-aarch64-static` is on PATH. The supplied `gbs_lld.conf` uses Base `20261119.042539` and Unified `20261120.082536`, whereas 1246354 used Base `20261202.015542` and Unified source snapshot `20261127.023012` plus packages built in that failed job. Reusing the local config would change the toolchain/dependencies. The published failed snapshot has the source manifest and RPM files, but its AArch64 repository lacks `repodata/repomd.xml`; it is not by itself a ready GBS package repository. `admission.json` records these checks.

## Minimum controlled operation

1. On the **original 1246359 build worker**, if its isolated GBS build root survives, retain its exact source checkout, Base `20261202.015542`, dependency RPM files/hashes, GBS configuration and QEMU/runtime identity. Use the CI's *documented package-only retry* mechanism for `enlightenment` AArch64. If the worker has been cleaned, reconstruct a new isolated package root from the 1246354 source manifest and exact candidate Base/Unified dependency closure, including the 265 dependency identities. Do not substitute the older local `gbs_lld.conf` repositories.
2. Rebuild only `enlightenment` with the original source RPM payload (`7fcbd25e73ae0eff38a1807d2180b168be4eee2b03b22287fe5c393582acdbe5`) and unchanged spec. [Tizen's GBS documentation](https://github.com/Samsung/tizen-docs/blob/master/docs/platform/reference/gbs/gbs-build.md) describes a package selector such as `--binary-list=enlightenment`; the actual CI invocation must be checked against its preserved config before execution. Retain the complete build log, `build.ninja`, Meson log, `compile_commands.json`, linker executable and hash, and every referenced response file. In the build root, `ninja -C builddir -t commands tests/enlightenment-tests` can reconstruct Ninja's command text; capture the executed final linker argv as well, because command text alone does not prove which binary ran.
3. Before the normal package `%check`, if the isolated test binary and suitable tracing/debug symbols are available, run `EProfileSummary.DirectPresentationSlowFrameRootCauseAndTraceExport` in roughly 20 **separate, bounded** invocations. Save each exit status, wall time, actual trace JSON, the two no-op span `record.value` durations, and the GBS/QEMU identity. The existing test does not print those two durations or its trace on failure; a trace hook/debugger or separate diagnostic build is needed to record them. Do **not** infer them from the test's total 54 ms duration. Keep any diagnostic instrumentation out of the original package build and full `%check`.
4. Execute the **unaltered complete `%check`** for the retried package. Preserve all 1,617 results and any new failures. If it passes and the isolated repetitions show no stable regression, the package is suitable for consideration in resuming GC image generation. A pass does not make the mismatched 1246357 comparison a strict A/B. If the trace assertion fails again, inspect the actual two span durations and trace state transition before changing any test or linker code.

## Causal assessment and image decision

The observed `%check` assertion requires trace `"streak":2`, while the capture code coalesces an individual no-op span only if its measured duration is below 1 ms. A `nanosleep(50 µs)` request does not guarantee that limit under scheduling or QEMU. This remains a **mechanism hypothesis** because the failed run's raw trace and two span timings were not retained. The Guarded GC patch's new default branch applies to ELF32 ARM and does not directly apply to this AArch64 target; the target already configured explicit `--gc-sections`. No linker error was recorded. See the prior convergence report for source lines and hashes.

**Current recommendation: do not restart the full GC QuickBuild yet.** Obtain a true package-only retry with the frozen 1246354 context, complete `%check` and final link evidence, then decide whether to resume image generation. No LLVM Gerrit, GC flags, assertions, production image, or system settings were changed.

| Required result | Status |
|---|---|
| Exact enlightenment AArch64 retry | BLOCKED: no safe package-only entry exposed |
| Approximately 20 isolated single-test repetitions | NOT_TESTED: matching AArch64 runtime/build root unavailable |
| Actual trace and two no-op span durations | UNKNOWN |
| Final linker argv and response files | UNKNOWN |
| Candidate LLVM RPM and packaged `lld` identity | PASS: hashes recorded; executed process UNKNOWN |
| Complete original `%check` on retry | NOT_TESTED |
| GC image-build restart | HOLD pending package-level result |

## Evidence and integrity

`gbs-aarch64-report.html` is the exact authenticated report body (SHA-256 `bac4f117081a25415ace88da4f8c1af0c769e86fed442e275a7a812aa7b5b76f`); `admission.json`, `quickbuild-run-form.json` and `llvm-identity.json` record the checks. `SHA256SUMS` covers these files. The temporary browser profile was removed after read-only form inspection. Original investigation files remain unchanged.
