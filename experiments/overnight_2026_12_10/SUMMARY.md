# Overnight LLVM/LLD results for PM review

Execution followed the authority in `pm/CODEX_TASKS_2026-12-10.md` and `pm/PM_HANDOVER.md`. The work used saved RPi4 Tizen inputs only; no device, QuickBuild, Gerrit submission, RPM rebuild, or upstream push was used. **None of these results is a TV product runtime measurement.** Each figure below retains its original comparison scope; figures from different experiments must not be added.

| Task | Status; research-main evidence commit | Key result in its original scope | Evidence | Remaining gate; next action |
|---|---|---|---|---|
| T4, ThinLTO config review base | PASS; `caa44f9a4ca0c49c5d911507ecb07868c371c3f7` | Current QB master changed snapshot metadata only; Base/Unified project configs unchanged; default-off patch applies and 16/16 macro cases pass. | [T4 report](../comprehensive_delivery_batch_01/task_c_thinlto/REVIEW_BASE_REFRESH_2026-12-10.md) | Config-owner review and actual package opt-outs/ABI gates before a Unified experiment; no QB run. |
| T3, ThinLTO runtime helper binding | PASS for static investigation; `f181bb003759f4e38a2aea0e048f8c6893cd8308` | GStreamer: 111/157 saved ThinLTO ELF gained 354 GCC helper imports; 99 Baseline ELF contained an exact 64-bit `_udivmoddi4` copy. Two original-linker relinks reproduced exact SHA. The 157-ELF `.text` sum fell 109,360 B in the original ThinLTO pair, with causation only partly resolved. | [T3 report](../thinlto_runtime_helper_binding_2026_12_10/REPORT.md) | Public ABI, loader and runtime performance remain unverified; keep ThinLTO default-off. |
| T1, formal EHABI/RELR regression | PASS for local LLD build/regression; `d118fbcd2de2380f17bacf15b770c70356ccb5e9` | E (EHABI fix) full `check-lld`: 2,559 PASS, 624 UNSUPPORTED, 0 FAIL; C (RELR+EHABI): 2,560 PASS, 624 UNSUPPORTED, 0 FAIL. Focused cases: 6/6 and 7/7. Saved formal patches unchanged. | [T1 report](../formal_regression_2026_12_10/REPORT.md) | External review, ARM exception behavior, component and product validation still needed. The already authorized T1 EHABI delivery-matrix line was updated in its T1 commit; T7 makes no further direct edit. |
| T2, post-fix Safe ICF component relink | PARTIAL; `fb56d5a5036ebb033519be9acb2f071d794609e7` | 169/169 surviving GStreamer/Dali3 outputs had exact original-linker SHA replay. With the EHABI-fixed linker, Safe ICF versus `--icf=none` reduced GStreamer ELF sum 17,264 B and Dali3 ELF sum 171,056 B; 397 named new fold groups classified SAME, zero mixed. | [T2 report](../safe_icf_postfix_components_2026_12_10/REPORT.md) | Unnamed folds and actual EHABI exception semantics remain NOT_VERIFIED; RPM and runtime NOT_TESTED. Do not attribute old pre-fix image gains to the repaired linker. |
| T5, native libcall priority prototype | PARTIAL; promotion **NO-GO**; `f2f6d3b29cf41177a88c28bbc52722f6fdb67ee6` | Prototype full `check-lld`: 2,560 PASS, 624 UNSUPPORTED, 0 FAIL. All 157 saved GStreamer ThinLTO outputs had exact original-linker replay. Prototype extracted 326 native `libgcc.a` members across 113 outputs, but left 535 dynamic helper imports versus native Baseline 278; `.text` was 5,500 B above native. | [T5 report](../lld_libcall_static_binding_prototype_2026_12_10/REPORT.md) | Transitive GCC helper imports and ABI remain unresolved; Dali3 saved bitcode set incomplete. Do not submit or enable this local prototype. |
| T6, image helper census | BLOCKED; `48b7caac6d3680ad0fcce8fa9f6cad864a1ff792` | Existing GCC 14.2.0 `libgcc.a` identified; the required already extracted 2,838 Baseline 1247737 rootfs ELF tree is absent. No census count was produced. | [T6 report](../hwdiv_helper_census_2026_12_10/REPORT.md) | Supply the already extracted ELF tree or separately authorize isolated extraction of the local archive. No ISA, memory or performance inference. |
| T7, PM handover | PASS; this summary's delivery commit is recorded in `STATUS.json` after push | This evidence index and review-only change suggestions were produced. | This file and [task status](STATUS.json) | PM decides which proposed matrix/HQ wording to adopt. |

## Review-only proposed changes

These are **pending diff text**, not edits to the three target files. Paths and current claims are shown so the PM can review attribution before applying anything. The T1 authorized delivery-matrix EHABI line already records the E/C full-suite results and need not be changed again.

### `experiments/tv_optimization_delivery_2026_12_09/TECH_MATRIX_15.md`

```diff
@@ ThinLTO, row 3: append to evidence and gate
+ GStreamer saved-link audit: 111/157 ThinLTO ELF gained 354 GCC helper imports; 99 native outputs contain an exact 64-bit helper copy. Local LLD archive-priority prototype passed check-lld but retained 535 imports versus native 278 and increased .text 5,500 B over native; prototype promotion NO-GO. These are package/link-input results, not TV runtime gains.
@@ Safe ICF, row 2: append to post-fix evidence and gate
+ EHABI-fixed linker component replay: 169/169 exact original-linker SHA; GStreamer ELF −17,264 B, Dali3 ELF −171,056 B under --icf=safe versus --icf=none. 397 named new fold groups SAME; unnamed folds and actual exception handling remain unverified. Old image figures predate the fix.
@@ ARM Hardware Divide, row 7: append to gate
+ Image-wide helper census BLOCKED because already extracted 1247737 rootfs ELF bytes are unavailable. No fleet ISA or product benefit conclusion follows.
```

### `experiments/comprehensive_delivery_batch_01/DELIVERY_MATRIX.md`

```diff
@@ ThinLTO default-off Base support, row 12: clarify review base
- Current scm/meta/qb master clean apply, 16/16 prior macro cases
+ Current scm/meta/qb master 998eedd77ef12a315d51681a5329a6f332045065: Base/Unified project_config unchanged from prior review base; default-off patch clean apply and refreshed 16/16 macro cases. External config-owner review not submitted.
@@ ThinLTO package experiments, row 14: add blocker
+ GStreamer helper binding audit and local prototype show unresolved transitive GCC_* imports; prototype is NO-GO for platform enablement. Native archive, public ABI and consumer gates remain.
@@ Safe ICF default policy, row 11: add repaired-linker scope
+ EHABI-fixed linker has component-only static relink evidence (GStreamer and Dali3); full exception behavior and corrected image/product validation remain outstanding. Do not substitute pre-fix image savings.
```

### `experiments/tv_optimization_delivery_2026_12_09/HQ_SUMMARY_ZH_EN.md`

```diff
@@ Chinese formal-delivery paragraph: append
+ 本地正式分支组合回归已通过：EHABI 修复 2,559 项、RELR+EHABI 2,560 项 check-lld 测试，均 0 FAIL；未提交 Gerrit，尚无产品兼容性结论。
@@ Chinese representative-component paragraph: append
+ EHABI 修复版 Safe ICF 在保存的 GStreamer/Dali3 链接输入上分别减少 ELF 17,264/171,056 字节；只验证了 397 个具名折叠组，异常运行语义未全部验证。ThinLTO 运行库 helper 绑定仍有 ABI 风险，本地优先级原型不建议推广。
@@ English management summary: append equivalent scope-limited statement
+ Local LLD regression passed for the independent EHABI fix (2,559 tests) and combined RELR+EHABI tree (2,560 tests), with zero failures. Repaired Safe ICF component relinks saved 17,264 and 171,056 ELF bytes in GStreamer and Dali3 respectively; full exception/runtime compatibility is unverified. The native helper-priority prototype is a no-go. No TV product benefit is claimed.
```

No direct modification of these three files was made by T7. The `-Oz`, MLGO and Orderfile exclusions remain in force. RPi4 Kernel DCE remains an independent internal-machine build task, not a result of this overnight run.
