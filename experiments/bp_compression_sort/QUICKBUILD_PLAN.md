# LWE common BP Compression Sort — bounded QuickBuild experiment

Status: PREPARED, NOT_SUBMITTED. No new image or LLVM build was started. Native BP is already present; a new compiler implementation is unnecessary for this package experiment.

## Freeze inputs before dispatch

Use the authenticated **current** `sandbox/liushanshan/lld` tip and preserve all existing changes. Store commit/parent, source snapshot, LLVM RPM VCS, actual native ld.lld SHA256, toolchain/host wrapper, base+unified repositories, target ARMv7l, headed profile, package manifests, image generation settings and compression. The cached `2c661e1...` is not an assertion of current branch identity.

Both sides must have identical existing RELR, GC, ICF, LTO, page size, optimization and safety settings. In particular, if Guarded RELR is now default, leave it enabled on **both** sides. This local BP experiment used older no-RELR inputs and has not measured the interaction with the present Guarded RELR branch. Do not use its exact percentage as a predicted QuickBuild result.

Use identical LWE source/version/patches, dependencies (including dali-adaptor), clang/LLD binary, response files, RPM macros/spec, strip/debuginfo and RPM payload compressor. Capture all identities. Any source/repository drift makes a whole-image attribution invalid.

## Single target change

Baseline: unchanged target link.
Candidate: only `starfish.shared_library` with `TARGETNAME STREQUAL "lightweight-web-engine.common"` appends `-Wl,--bp-compression-sort=both`.

`proposal/lwe-common-bp-both.patch` is an illustrative diff against the saved source. Reapply/rebase the small block onto the frozen current source and **retain any existing RELR block or other optimization code**. Do not replace LDFLAGS or edit global clang.cfg/system RPM macros. Do not affect TV, static target, host programs, boot loaders, kernel/vDSO or unrelated packages.

The independent LLVM Gerrit patch adds only tests/documentation. Do not rebuild LLVM just to obtain this already-available flag unless normal release validation requires that build.

## Build budget and evidence

Start with one package build, make/ninja -j1, one link at a time. Use an isolated CI worker and fixed worker CPU affinity/cgroup (e.g. two allowed CPUs), a documented per-link virtual-memory budget of at least the already-tested 4 GiB, explicit physical memory headroom and a bounded timeout. Determine the appropriate cold-build CI timeout from its baseline; do not copy the 120 s native replay timeout to a complete package build. No shared-host settings are changed by this plan. --threads=1 alone does not constrain the existing BP pool.

Save complete final clang and native LLD argv, response files, link map, dependency identities, GNU time attached directly to native LLD, BP verbose output, warnings, exit code, unstripped/stripped ELF, debug artifacts and **real** GBS/QuickBuild RPMs. Replay baseline first and prove equality or explain differences.

Measure official RPM size, compressed payload, unpacked ELF sizes and sections, exact compressor/version/flags, wall/CPU time and RSS. The local `*-bp-probe` RPMs omit dependency/script metadata and must never be deployed as substitutes.

## Static gates

- Single BP option is the only effective link option change; input hashes match.
- SONAME, ordered DT_NEEDED, exports/types/visibility/version, TLS semantics, loader requirements match.
- Complete REL/RELA/RELR decode and input-section/implicit-addend semantic validation for the actual new layout, including Guarded RELR if active. Never compare only raw r_offset.
- GNU_RELRO, BIND_NOW, GNU_STACK, PT_LOAD permissions/alignment and W^X/TEXTREL retain intended properties; document layout changes.
- Parse ARM exidx/extab, inspect branch thunks/veneers and validate unwind. Current local LWE function/both changes the generated thunk's descriptor coverage. Do not close this gate based on static dynamic-ABI PASS.
- Verify toolchain/data compression and deterministic same-input repeats. Stop on new linker errors, unexpected ABI/safety changes or runaway resource usage.

## Device / image gates (separate authorization and test stage)

Before deployment, resolve thunk unwinding with targeted normal and async stack unwinding/backtrace tests (including PCs in/around generated veneers), then LWE UI/rendering/JS/network/media/plugin functional and crash/error paths. Compare startup/load latency, working-set/PSS/private dirty, instruction/data-cache locality and page faults on the real device with matched workload/cache state. BP is a compression objective, not a proven startup optimization.

Only after package correctness gates pass, build strictly matched baseline/candidate headed images; do not rebuild unrelated package variants solely for coverage. Store package versions, duplicate/hardlink handling, rootfs used bytes, compression settings, image/partition sizes and checksums. An unchanged fixed partition size can hide used-space changes. Do not sum local compressed ELF reductions as image benefits.

Acceptance: actual compressed runtime RPM benefit with agreed link-resource budget and no unexplained ABI/security/functional/unwind regressions. Do not invent a percentage threshold post hoc. Tiny nsjail gains do not justify global rollout.

Rollback: remove only the target-level BP block, rebuild with the same frozen inputs and recover saved baseline through the normal test release process. No production replacement, flashing or rollback execution is performed by this plan.
