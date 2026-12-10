# Owner-only formal review steps: RELR, ARM EHABI ICF, ThinLTO

> **2026-12-10 PM 更新（提交前先读）：**
> - **EHABI 正式分支回归已完成**（[T1 报告](../formal_regression_2026_12_10/REPORT.md)）：在 `tizen_base` `d690b3a` 上，单独 EHABI 2,559 通过 / 0 失败，与 RELR 合并 2,560 通过 / 0 失败。下文第 2 节"提交前必须在正式分支回归"的要求已满足。
> - 2026-12-10 只读查询远端 `tizen_base`，仍为 `d690b3a182db27ea100b574c5b31c352ffc90aef`。提交时请再执行一次 `git rev-parse HEAD`：若仍是 `d690b3a`，现有回归结果直接适用；若已变化，需要先重跑 check-lld。
> - **提交说明请使用新版 `SUBMIT_MESSAGE.txt`**（[RELR](../comprehensive_delivery_batch_01/task_a_relr/SUBMIT_MESSAGE.txt)、[EHABI](../comprehensive_delivery_batch_01/task_b_ehabi/SUBMIT_MESSAGE.txt)、[ThinLTO](../comprehensive_delivery_batch_01/task_c_thinlto/SUBMIT_MESSAGE.txt)）。旧的 `REVIEW_MESSAGE.txt` 引用了研究仓库内部的 REPORT.md 和旧测试源码版本，不适合直接用作 Gerrit 提交说明，仅作归档保留。
> - ThinLTO 配置补丁的评审基线已刷新到 `scm/meta/qb` master `998eedd`（[刷新记录](../comprehensive_delivery_batch_01/task_c_thinlto/REVIEW_BASE_REFRESH_2026-12-10.md)）。

**No Gerrit or QB submission was performed here.** These are three independent reviews. The commands below use clean checkouts and require the owner to verify the current remote branch; the saved test counts are tied to their stated source revisions and must not be attached to a different HEAD as if rerun.

## 1. Guarded RELR for LLVM `tizen_base`

Saved six-file patch: [formal-relr.patch](../comprehensive_delivery_batch_01/task_a_relr/formal-relr.patch), SHA-256 `b683e10c4dfbfbf29d1f5a506387e3404c934e9f21befbc4ac403f9252da82ef`. It was built independently against formal `tizen_base` HEAD `d690b3a182db27ea100b574c5b31c352ffc90aef`; focused lit **1/1** and standard `check-lld` **2,557 passed, 624 unsupported, 0 failed**. Source/test details and the proposed commit message are in [the RELR packet](../comprehensive_delivery_batch_01/task_a_relr/REPORT.md) and [review text](../comprehensive_delivery_batch_01/task_a_relr/REVIEW_MESSAGE.txt).

```bash
export RESEARCH_REPO=/absolute/path/to/lld_optimization
export LLVM_REVIEW=/absolute/path/to/fresh/llvm-review-checkout
git -C "$LLVM_REVIEW" fetch origin refs/heads/tizen_base
git -C "$LLVM_REVIEW" switch -c review/guarded-relr FETCH_HEAD
git -C "$LLVM_REVIEW" rev-parse HEAD
sha256sum "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_a_relr/formal-relr.patch"
git -C "$LLVM_REVIEW" apply --check "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_a_relr/formal-relr.patch"
git -C "$LLVM_REVIEW" apply "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_a_relr/formal-relr.patch"
git -C "$LLVM_REVIEW" diff --check
git -C "$LLVM_REVIEW" diff --stat
```

If the fetched HEAD is still `d690b3a...` and the diff exactly matches the saved patch, the prior regression evidence corresponds to this source. If HEAD differs, resolve any conflicts **without broadening the change**, then build LLD and rerun the focused lit and standard `check-lld` on that new source before submission. Recheck ARM ELF32LE, ordinary shared-link, retained libc/loader `GLIBC_ABI_DT_RELR` and explicit opt-out guards. Do not include Safe ICF policy or EHABI correctness changes in this review.

## 2. ARM EHABI ICF correctness as a separate LLVM review

Saved patch: [ehabi-correctness.patch](../comprehensive_delivery_batch_01/task_b_ehabi/ehabi-correctness.patch), SHA-256 `9cbf16c3f8b9d5676ac39bcdc60e59f6697414d89fe6938b2aa1eb1dda12170b`. Focused lit **6/6** and standard LLD **2,559 passed, 624 unsupported, 0 failed** were run on the **experimental Parent** `2c661e1c3976c8108987e05049af5cafd665a18d`, not on the formal branch. The patch previously applied cleanly to a then-current formal source, but that is only an apply check. [Packet](../comprehensive_delivery_batch_01/task_b_ehabi/REPORT.md) and [review text](../comprehensive_delivery_batch_01/task_b_ehabi/REVIEW_MESSAGE.txt) preserve the exact rationale.

```bash
export LLVM_EHABI_REVIEW=/absolute/path/to/another/fresh/llvm-review-checkout
git -C "$LLVM_EHABI_REVIEW" fetch origin refs/heads/tizen_base
git -C "$LLVM_EHABI_REVIEW" switch -c review/arm-ehabi-icf FETCH_HEAD
git -C "$LLVM_EHABI_REVIEW" rev-parse HEAD
sha256sum "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_b_ehabi/ehabi-correctness.patch"
git -C "$LLVM_EHABI_REVIEW" apply --check "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_b_ehabi/ehabi-correctness.patch"
git -C "$LLVM_EHABI_REVIEW" apply "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_b_ehabi/ehabi-correctness.patch"
git -C "$LLVM_EHABI_REVIEW" diff --check
git -C "$LLVM_EHABI_REVIEW" diff --stat
```

**Formal-branch build, ARM Safe/All ICF focused lit and complete `check-lld` are mandatory before this change can be represented as formally regression-tested.** Preserve the independent correctness scope: same/different inline unwind, CANTUNWIND, `.ARM.extab`, PREL31 section-start/addend and non-ARM boundary. Do not combine it with the Tizen Safe ICF default-enable policy. A post-fix component/EHABI runtime gate and image benefit remain separate.

## 3. Default-off ThinLTO configuration review

The [configuration packet](../comprehensive_delivery_batch_01/task_c_thinlto/REPORT.md) records `scm/meta/qb` master HEAD `17ee556f21f4eaa86b5c4917e95b7dd03d4e1d47` as of 2026-12-08. The [Base support patch](../comprehensive_delivery_batch_01/task_c_thinlto/base-default-off.patch) is the **first and only** review proposed now. It leaves `_with_thinlto` undefined by default, preserves `-fno-lto` and GCC paths, synchronizes Clang compile/link flags, uses one ThinLTO job and sets `NM=llvm-nm` conditionally. The [Unified ARMv7l experiment switch](../comprehensive_delivery_batch_01/task_c_thinlto/unified-armv7l-experiment.patch) is a separate draft; **do not apply it in the default-off review**.

```bash
export QB_REVIEW=/absolute/path/to/fresh/scm-meta-qb-checkout
git -C "$QB_REVIEW" fetch origin refs/heads/master
git -C "$QB_REVIEW" switch -c review/thinlto-default-off FETCH_HEAD
git -C "$QB_REVIEW" rev-parse HEAD
git -C "$QB_REVIEW" apply --check "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_c_thinlto/base-default-off.patch"
git -C "$QB_REVIEW" apply "$RESEARCH_REPO/experiments/comprehensive_delivery_batch_01/task_c_thinlto/base-default-off.patch"
git -C "$QB_REVIEW" diff --check
git -C "$QB_REVIEW" diff --stat
```

The saved 16-case macro expansion and Meson precheck are tied to the recorded project_config content. If current master differs, the owner must inspect the effective macros and rerun the applicable local tests. The Unified experimental switch stays blocked until the actual QB rebuild set, per-package `_lto_disable` implementation, weak dynamic exports, runtime `libgcc_s` version needs and public native archive contracts are reviewed. Dali3 and GStreamer ThinLTO strict ABI gates remain open.

## Owner submission gate

For each **separate** checkout, inspect `git diff`, stage only its intended files, use the organization's required sign-off/Change-Id hook, and verify the final commit message against that change's `REVIEW_MESSAGE.txt`. The owner then uses the configured Gerrit remote to push the commit to the matching review ref (`refs/for/tizen_base` for LLVM, `refs/for/master` for `scm/meta/qb`). Do not push a patch to Gerrit if its current-target regression or policy gates above are unresolved. Keep test logs, source HEAD and patch SHA attached to each review; do not reuse an independent Parent test count as a formal-branch result.
