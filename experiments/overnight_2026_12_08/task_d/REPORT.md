# Task D — Guarded RELR formal integration review

**Decision: Conditional GO for a reviewable toolchain change; product rollout BLOCKED.** No Gerrit submission, QuickBuild, device access or patch change was made.

## Source and experimental evidence

The current known formal `sandbox/liushanshan/lld` ref is `2c661e1c3976c8108987e05049af5cafd665a18d`. The Guarded RELR experiment commit `3bf2e511e562a4b434ebe0cfffc84fb694c897f5` is its direct child. The existing six-file patch (`guarded-relr-existing.patch`) applies cleanly to the available LLVM tree by `git apply --check`; this is a **migration-readiness check**, not a fresh build/test or proof the remote branch has not moved. `source-identity.txt` records refs and change scope. Formal migration can use that commit after refreshing the remote ref and rechecking the exact parent. The experimental patch modifies LLD ELF config/driver/synthetic sections/writer and adds `tizen-arm-default-relr.s`; it does not require a Clang core change.

Matched headed ARMv7l images 1247737/1245047 show 0→1,329 RELR ELFs, preserved total relative target count **2,303,748**, `−6,918,456 B` dynamic relocation data and `−6,783,840 B` ELF bytes. The downloaded image tar.gz was **117,941 B larger**, so no compressed-image win is established. Device probes found repeatable geocoding/LWE target mapping PSS reductions with unchanged Private Dirty, but system PSS and full functionality remain inconclusive. These observations come from existing `experiments/quickbuild_image_validation/matched_baseline_1247737/REPORT.md` and device followups; no experiment was repeated here.

## Guard contract and alternatives

The current guard activates only for ordinary little-endian `EM_ARM` shared links with one partition, regular layout/security options, and no explicit packing mode. It runs after `--as-needed` liveness and requires a retained `libc.so.6` input that depends on `ld-linux.so.3` and defines `GLIBC_ABI_DT_RELR`; the linker adds the matching version need when it emits RELR. It excludes executables/PIE, relocatable and special links, linker scripts/PHDR control and other listed modes. The source patch and existing lit file specify the exact predicate and explicit modes. This is a **link-input** guard, not proof that arbitrary deployed loaders support RELR.

| Integration location | Assessment |
|---|---|
| LLD guarded default | Best candidate for the already demonstrated image policy: has actual input libc version, after-as-needed state and output mode. Downstream maintenance cost is six files and standard linker tests. |
| Clang Driver | Simpler flag forwarding but lacks retained libc/loader evidence and misses direct LLD invocation; unsuitable as equivalent global safety guard. |
| `project_config` | Useful for explicit per-package opt-in/opt-out, but macros cannot establish each final link's libc/verdef/loader identity. Keep default off outside guarded scope. |
| Component `-Wl,-z,pack-relative-relocs` | Suitable for a separately reviewed single-package A/B with pinned loader; it is an explicit experiment, not validation of the global guard. |

The current `-z nopack-relative-relocs` is **not a universal precedence override**: combined with explicit `--pack-dyn-relocs=relr`, the latter can still yield RELR. The existing lit test encodes this behavior. Formal packaging must prohibit contradictory flags or define one audited opt-out contract and assert the resulting dynamic tags. Do not assume the text spelling alone disables RELR.

## Remaining gates

- Re-run the patch's standard lit case and `check-lld` on the exact formal branch and compiler build; the existing experiment's standard test results were not reproduced in this task.
- Freeze glibc/loader hash and `GLIBC_ABI_DT_RELR` version policy for update, downgrade and recovery paths. Test fallback to a non-RELR image and OTA rollback before rollout.
- Resolve or owner-triage `privilege-checker-integrity.service` behavior and `/opt/dbspace/.policy.db` recovery discrepancy. No direct Toolchain cause was established; security acceptance remains BLOCKED.
- Cover LWE business/loader and previously unverified addend groups, nsjail security negatives, relevant startup services and real device stability. Chromium's 933,184 ordinary relative relocations remain a separate Guard coverage diagnosis; do not widen safety predicates merely to include it.

**Next step:** refresh official ref, apply the exact experimental commit to a dedicated formal review branch, run standard linker tests and a controlled rebuild on matching snapshot, then seek service/security owner closure. Do not enable globally or assert product No-Regression yet.
