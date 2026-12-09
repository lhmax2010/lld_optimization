# Formal `tizen_base` LLD regression: EHABI and RELR + EHABI

**Status: PASS for local build and `check-lld` regression.** This does not establish component, device, or product compatibility. No Gerrit change was submitted.

## Input identity and isolation

- Fetched `tizen_base` HEAD: `d690b3a182db27ea100b574c5b31c352ffc90aef`, unchanged from the [RELR-only formal run](../comprehensive_delivery_batch_01/task_a_relr/REPORT.md). That earlier run remains 2,557 passed, 624 unsupported, 0 failed; no new RELR-only tree was needed.
- Saved RELR patch SHA-256: `b683e10c4dfbfbf29d1f5a506387e3404c934e9f21befbc4ac403f9252da82ef`.
- Saved EHABI patch SHA-256: `9cbf16c3f8b9d5676ac39bcdc60e59f6697414d89fe6938b2aa1eb1dda12170b`.
- E tree = HEAD + EHABI. C tree = HEAD + RELR + EHABI, applied in that order. Each `git apply --check` and `git diff --check` passed. Original patch files and original source worktree were not modified.
- Both trees used separate NVMe scratch worktrees and build directories. Configuration: Release, assertions ON, LLD project, ARM/AArch64/X86 targets, host GCC/G++, Ninja. Build command: `ninja -j4 lld llvm-mc llvm-readelf FileCheck`. Test command: `ninja -j2 check-lld` with `LLVM_LIT_ARGS='-sv -j 2'` (confirmed two lit workers).

| Tree | `ld.lld` SHA-256 | Build wall / max RSS | Full `check-lld` | Check wall / max RSS | Focused lit |
|---|---|---:|---|---:|---|
| E | `92770139c2888ea02d4619e96a78f7a6fddc70b834b0d2b9aecfc294207170a5` | 18:32 / 2,293,888 KiB | 2,559 PASS; 624 UNSUPPORTED; 0 FAIL (3,183 total) | 1:30 / 638,664 KiB (second clean test run) | 6/6 PASS |
| C | `f8ea8cf44840ae3745a1883cca1e356eea8b441b4c81abcb02cc55d39f68a0f4` | 17:36 / 2,294,352 KiB | 2,560 PASS; 624 UNSUPPORTED; 0 FAIL (3,184 total) | 3:34 / 922,448 KiB (includes initial test-tool build) | 7/7 PASS |

Both binaries report LLD 22.1.8 and the same source commit. The embedded version string carries a stale local build path; source commit, patch hashes, worktree content, and binary hashes identify the actual builds.

The six focused EHABI cases were `arm-bl-v6.s`, `arm-icf-ehabi-descriptors.s`, `arm-icf-exidx-start-offset.s`, `arm-thunk-multipass-plt.s`, `icf-ehabi-non-arm.s`, and `arm-icf-exidx.s`. C additionally passed `tizen-arm-default-relr.s`. These are included in the full suite; focused counts are not added to full counts.

## Evidence and limits

Command evidence: `git fetch gerrit refs/heads/tizen_base`; `git rev-parse gerrit/tizen_base`; `sha256sum` on the two saved patches and the built linkers; CMake cache key inspection; the build and test commands above. Full build and lit logs, timing output, and binaries remain in local scratch/evidence storage. The public record contains identities and aggregate results only.

No unexplained test failure occurred, so an unpatched HEAD comparator was not needed. The E linker is retained for the repair-after-ICF component replay. **EHABI correctness in real ARM applications remains NOT_TESTED**; this regression is a prerequisite for component verification and formal review, not a Safe ICF default-policy approval.
