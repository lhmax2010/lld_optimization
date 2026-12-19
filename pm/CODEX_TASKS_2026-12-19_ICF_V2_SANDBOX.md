# Codex task — ICF v2 onto Gerrit sandbox `lld-qb-icf` (I-3), 2026-12-19

[LLVM/LLD 线]. **User authorization (2026-12-19):** add new commits directly on `sandbox/liushanshan/lld-qb-icf` of `platform/upstream/llvm` and push directly to that branch (sandbox, no review). This authorization covers only this branch and only a fast-forward push. Do not create other branches, do not use `refs/for/*`, and do not start QB.

## Pre-verified by PM (12-19, read-only)

- Local clone: `/home/linhao/lss/LLD_Optimization/experiments/phase3b-quickbuild/repository.git`, remote `gerrit` (SSH). Remote-tracking ref `gerrit/lld-qb-icf` already fetched.
- Remote head `sandbox/liushanshan/lld-qb-icf` = `96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90`, parent `2c661e1c`. Its changed lines equal `patches/03` exactly.
- `git apply --cached` of 03a, 04, 04a, 05, 05a, 05b in that order applies cleanly on `96bcbbe6`.
- `lld/ELF` on `2c661e1c` is identical to `tizen_base` `67192b4e` (only lld CMake differs).

## Steps

0. **Fresh state check.** `git fetch gerrit` the branch. If the remote head is not `96bcbbe6`, **STOP** and report the new head; do not rebase or merge.
1. **Six commits.** Create a separate worktree (outside the research repo, on the scratch volume) at `96bcbbe6`. Apply each patch from `lld_optimization_publish/patches/` with `git apply --index`, one commit per patch, in this order and with these subjects. Write a 2–4 line body for each from the "Why" column. Use the repository's existing git identity; do not change git config.

   | Patch | Subject | Why (for the body) |
   |---|---|---|
   | 03a | `[LLD Optimization] Pin ICF off in two ARM layout tests` | `arm-bl-v6.s` and `arm-thunk-multipass-plt.s` use identical symbol-less filler sections to force branch thunks. With Safe ICF on by default those fillers fold, which changes the expected layout. Pass `--icf=none` on the affected links. |
   | 04 | `[LLD Optimization] Keep ARM sections with different EHABI unwind data apart in ICF` | ICF does not compare `.ARM.exidx` (SHF_LINK_ORDER). Folding keeps only the survivor's entry, so a function can inherit `CANTUNWIND` or another personality. Compare inline/CANTUNWIND descriptors and personality. Keep sections that reference `.ARM.extab` unique. |
   | 04a | `[LLD Optimization] Require EHABI entries to describe the section start` | Compare an exidx entry only if its code symbol value and the first `R_ARM_PREL31` implicit addend are both zero. An entry that starts inside the section describes a different range. |
   | 05 | `[LLD Optimization] Fold ARM sections with identical .ARM.extab data` | Sections that reference `.ARM.extab` may fold when the extab bytes and relocations (offset, type, target, implicit addend) are identical. Unknown encodings stay unique. |
   | 05a | `[LLD Optimization] Avoid narrowing r_offset in the EHABI ICF signature` | Make the `uint32_t` conversion explicit so a host Clang build has no narrowing error. |
   | 05b | `[LLD Optimization] Add negative EHABI ICF test` | Differences in type, personality, LSDA, offset or relocation must prevent folding under `--icf=safe` and `--icf=all`. |

   Check: `git diff --stat 96bcbbe6..HEAD` touches only `lld/ELF/ICF.cpp` and the `lld/test/ELF` files from these patches. Otherwise **STOP**.
2. **Regression on this exact tree.** Build `lld` from the worktree with host Clang, reusing the I-2 host build method; the build directory stays on scratch. Run the full `check-lld`. Gate: **0 failures**, and the discovered and unsupported counts equal I-2b (3,184 / 625). If either gate fails, **STOP** before pushing.
3. **Same linker behavior (if the I-1b dali3 build root still exists).** Re-run the 14 recorded dali3-adaptor final links with this `ld.lld` and the I-1b inputs. Gate: 14/14 outputs byte-identical to the I-1b L2 outputs. If the build root no longer exists, record `NOT_TESTED` and continue.
4. **Push.** `git push gerrit HEAD:refs/heads/sandbox/liushanshan/lld-qb-icf`, a plain fast-forward with no `--force`. If Gerrit rejects it (permission, Change-Id, non-fast-forward or anything else), **STOP** and report the message verbatim. Do not retry with other refs or options.
5. **Confirm.** `git ls-remote` shows the new head equal to local `HEAD`. Record the 6 commit SHAs.

## Rules

Follow `pm/CODEX_TOKEN_RULES.md`. Only this sandbox branch may be pushed. Do not start QB, do not connect devices, do not touch other Gerrit branches or Orderfile directories/locks. Do not commit private paths or build trees to the research repo. Do not edit the HQ report, weekly reports or matrix.

Output: `experiments/icf_v2_package_2026_12_18/i3-*` (commit list with SHAs, diff stat, check-lld summary, relink comparison, push result) and `i3-REPORT.md` (≤ 1 page). One commit to research main. Final report ≤ 6 lines.

## Report back

Remote head before and after; the 6 commit SHAs; check-lld counts; dali3 relink result (14/14 or NOT_TESTED); push result; research-repo commit SHA.
